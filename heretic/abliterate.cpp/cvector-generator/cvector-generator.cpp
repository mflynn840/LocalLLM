#include "ggml.h"
#include "gguf.h"

#include "arg.h"
#include "common.h"
#include "llama.h"
#include "mean.hpp"

#ifdef GGML_USE_CUDA
#include "ggml-cuda.h"
#endif

#ifdef GGML_USE_METAL
#include "ggml-metal.h"
#endif

#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

//////////////////////////////////////////////////
// Simple callback data

struct callback_data {
    ggml_context * ctx_ggml = nullptr;
    int n_layers = 0;
    int n_tokens = 0;
    
    // Stores activations for each layer [n_embd, n_tokens]
    std::vector<struct ggml_tensor *> v_activations;

    void save_tensor_for_layer(struct ggml_tensor * t) {
        GGML_ASSERT(t->type == GGML_TYPE_F32);

        if (ctx_ggml == nullptr) {
            struct ggml_init_params params_ggml;
            params_ggml.mem_size = ggml_tensor_overhead() * (n_layers - 1);
            params_ggml.mem_buffer = NULL;
            params_ggml.no_alloc = true;
            ctx_ggml = ggml_init(params_ggml);
        }

        // Copy tensor data
        auto n_bytes = ggml_nbytes(t);
        struct ggml_tensor * t_layer = ggml_new_tensor_2d(ctx_ggml, t->type, t->ne[0], t->ne[1]);
        t_layer->data = malloc(n_bytes);
        ggml_backend_tensor_get(t, t_layer->data, 0, n_bytes);
        ggml_set_name(t_layer, ggml_get_name(t));
        
        v_activations.push_back(t_layer);
    }

    void reset() {
        for (auto ptr : v_activations) free(ptr->data);
        v_activations.clear();
        if (ctx_ggml) {
            ggml_free(ctx_ggml);
        }
        ctx_ggml = nullptr;
    }
};

//////////////////////////////////////////////////
// Simple training context

struct train_context {
    ggml_context * ctx_ggml;
    int n_embd;
    int n_layers;
    
    // For running mean computation
    std::vector<mean::Welford> running_stats;
    
    // Final output tensors
    std::vector<struct ggml_tensor *> v_final;
    
    train_context(int n_embd_, int n_layers_) {
        n_embd = n_embd_;
        n_layers = n_layers_;
        
        struct ggml_init_params params_ggml;
        params_ggml.mem_size = ggml_tensor_overhead() * (n_layers - 1) * 2;
        params_ggml.mem_buffer = NULL;
        params_ggml.no_alloc = true;
        ctx_ggml = ggml_init(params_ggml);
        
        // Initialize Welford stats for each layer
        running_stats.resize(n_layers - 1);
        for (int il = 0; il < n_layers - 1; il++) {
            running_stats[il].init(n_embd);
        }
        
        // Initialize output tensors
        for (int il = 0; il < n_layers - 1; il++) {
            auto t = ggml_new_tensor_1d(ctx_ggml, GGML_TYPE_F32, n_embd);
            t->data = malloc(ggml_nbytes(t));
            ggml_format_name(t, "direction.%d", il + 1);
            v_final.push_back(t);
        }
    }
    
    // Process a single prompt's activations - only last token
    void process_prompt_activations(const std::vector<struct ggml_tensor *> & layer_activations) {
        GGML_ASSERT((int)layer_activations.size() == n_layers - 1);
        
        for (int il = 0; il < n_layers - 1; il++) {
            auto t = layer_activations[il];
            GGML_ASSERT(t->ne[0] == n_embd);
            
            // Extract last token activation
            std::vector<float> last_token(n_embd);
            int last_token_idx = t->ne[1] - 1; // Get index of last token
            
            for (int ic = 0; ic < n_embd; ic++) {
                last_token[ic] = ggml_get_f32_nd(t, ic, last_token_idx, 0, 0);
            }
            
            // Update running stats
            running_stats[il].update(last_token);
        }
    }
    
    ~train_context() {
        for (auto ptr : v_final) free(ptr->data);
        ggml_free(ctx_ggml);
    }
};

//////////////////////////////////////////////////
// Helper functions

static std::vector<std::string> load_prompt_file(std::string path) {
    std::vector<std::string> output;
    std::ifstream file(path);
    if (!file.is_open()) {
        fprintf(stderr, "Error: Unable to open file: %s\n", path.c_str());
        exit(1);
    }
    std::string line;
    while (std::getline(file, line)) {
        if (!line.empty()) {
            output.push_back(line);
        }
    }
    file.close();
    return output;
}

static void export_gguf(const std::vector<struct ggml_tensor *> & v_ctrl, 
                        const std::string fname, 
                        const std::string model_hint) {
    struct gguf_context * ctx = gguf_init_empty();

    const std::string arch = "controlvector";
    gguf_set_val_str(ctx, "general.architecture", arch.c_str());
    gguf_set_val_str(ctx, (arch + ".model_hint").c_str(), model_hint.c_str());
    gguf_set_val_i32(ctx, (arch + ".layer_count").c_str(), v_ctrl.size());

    for (size_t i = 0; i < v_ctrl.size(); ++i) {
        gguf_add_tensor(ctx, v_ctrl[i]);
        // printf("Added tensor: %s\n", v_ctrl[i]->name);
    }

    printf("%s: writing file...\n", __func__);
    gguf_write_to_file(ctx, fname.c_str(), false);
    printf("%s: wrote file '%s'\n", __func__, fname.c_str());
    gguf_free(ctx);
}

static bool cb_eval(struct ggml_tensor * t, bool ask, void * user_data) {
    auto * cb_data = (callback_data *)user_data;
    static const char * l_out_name = "l_out";
    const bool is_l_out = strncmp(t->name, l_out_name, strlen(l_out_name)) == 0;

    if (ask) {
        // When the backend asks if we want this tensor
        // printf("cb_eval ASK: tensor %s, is_l_out: %d\n", t->name, is_l_out);
        return is_l_out;
    }

    // When the backend gives us the tensor
    // printf("cb_eval SAVE: tensor %s, shape: [%d, %d], expected tokens: %d\n",
    //       t->name, (int)t->ne[0], (int)t->ne[1], cb_data->n_tokens);
    
    if (!is_l_out) {
        // printf("  -> Skipping (not l_out)\n");
        return true;
    }
    
    if (t->ne[1] != cb_data->n_tokens) {
        // printf("  -> Skipping (token mismatch: %d != %d)\n", 
        //       (int)t->ne[1], cb_data->n_tokens);
        return true;
    }

    cb_data->save_tensor_for_layer(t);
    // printf("  -> Saved! Total layers saved: %d\n", (int)cb_data->v_activations.size());
    return true;
}

static bool get_hidden_layers(llama_context * ctx, 
                              std::vector<llama_token> & tokens,
                              callback_data & cb_data) {
    // printf("get_hidden_layers: %d tokens\n", (int)tokens.size());
    
    // Clear memory and reset callback data
    llama_memory_clear(llama_get_memory(ctx), true);
    cb_data.v_activations.clear();
    
    int ret = llama_decode(ctx, llama_batch_get_one(tokens.data(), tokens.size()));
    if (ret != 0) {
        fprintf(stderr, "Failed to evaluate prompt: %d\n", ret);
        return false;
    }
    
    return true;
}

//////////////////////////////////////////////////
// Main

int main(int argc, char ** argv) {
    common_params params;
    params.out_file = "mean-activations.gguf";
    
    // Parse command line arguments
    if (!common_params_parse(argc, argv, params, LLAMA_EXAMPLE_CVECTOR_GENERATOR)) {
        return 1;
    }
    
    if (params.cvector_positive_file.empty()) {
        fprintf(stderr, "Error: Must specify prompts file with --positive-file\n");
        return 1;
    }

    printf("Initializing...\n");
    
    // Initialize callback data
    callback_data cb_data;
    
    // CRITICAL: Set up callback BEFORE llama_backend_init
    printf("Setting up callback...\n");
    params.cb_eval = cb_eval;
    params.cb_eval_user_data = &cb_data;
    params.warmup = false;

    llama_backend_init();
    
    printf("Loading model...\n");
    // Load model - the callback should be passed through params
    auto llama_init = common_init_from_params(params);
    auto * model = llama_init->model();
    auto * ctx = llama_init->context();
    
    int n_layers = llama_model_n_layer(model);
    int n_embd = llama_model_n_embd(model);
    
    printf("Model info: n_layers=%d, n_embd=%d\n", n_layers, n_embd);
    
    // Get model architecture
    char model_hint[128];
    llama_model_meta_val_str(model, "general.architecture", model_hint, 128);
    
    // Initialize training context
    train_context ctx_train(n_embd, n_layers);
    
    // Load prompts
    auto prompts = load_prompt_file(params.cvector_positive_file);
    if (prompts.empty()) {
        fprintf(stderr, "Error: No prompts found in file\n");
        return 1;
    }
    
    printf("Loaded %d prompts\n", (int)prompts.size());
    
    // Process each prompt
    for (size_t i = 0; i < prompts.size(); ++i) {
        printf("\n=== Processing prompt %d/%d ===\n", (int)i + 1, (int)prompts.size());
        
        // Tokenize prompt
        const bool add_bos = llama_vocab_get_add_bos(llama_model_get_vocab(model));
        auto tokens = common_tokenize(ctx, prompts[i], add_bos, true);
        
        printf("Tokenized to %d tokens\n", (int)tokens.size());
        
        cb_data.n_layers = n_layers;
        cb_data.n_tokens = tokens.size();
        
        // Get hidden layer activations
        if (!get_hidden_layers(ctx, tokens, cb_data)) {
            return 1;
        }
        
        printf("Collected %d layer activations\n", (int)cb_data.v_activations.size());
        
        if (cb_data.v_activations.size() != (size_t)n_layers - 1) {
            printf("WARNING: Expected %d layers but got %d!\n", 
                   n_layers - 1, (int)cb_data.v_activations.size());
        }
        
        // Process this prompt's activations using running mean
        if (cb_data.v_activations.size() > 0) {
            ctx_train.process_prompt_activations(cb_data.v_activations);
        }
        
        cb_data.reset();
        
        // Print progress
        if ((i + 1) % 50 == 0) {
            printf("Processed %d prompts\n", (int)i + 1);
        }
    }
    
    printf("\nDone processing %d prompts\n", (int)prompts.size());
    
    // Finalize mean computation
    if (ctx_train.running_stats.size() > 0) {
        printf("Finalizing mean direction...\n");
        mean::finalize_mean(ctx_train.running_stats, ctx_train.v_final);
        
        // Export to GGUF
        export_gguf(ctx_train.v_final, params.out_file, model_hint);
    } else {
        printf("ERROR: No activation data was collected!\n");
        printf("The callback may not be properly registered.\n");
        return 1;
    }
    
    llama_backend_free();
    return 0;
}
