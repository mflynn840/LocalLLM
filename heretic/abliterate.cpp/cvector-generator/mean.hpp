#include "common.h"
#include "llama.h"
#include "ggml.h"

#include <string>
#include <vector>
#include <math.h>

namespace mean {

// Welford's online algorithm for computing running mean and variance
struct Welford {
    int64_t count = 0;
    std::vector<float> mean;
    std::vector<float> m2; // for variance calculation
    
    void init(int size) {
        mean.resize(size, 0.0f);
        m2.resize(size, 0.0f);
    }
    
    void update(const std::vector<float>& sample) {
        count++;
        float delta;
        for (size_t i = 0; i < sample.size(); ++i) {
            delta = sample[i] - mean[i];
            mean[i] += delta / (float)count;
            m2[i] += delta * (sample[i] - mean[i]);
        }
    }
    
    void get_mean(std::vector<float>& output) const {
        output = mean;
    }
};

static void finalize_mean(
        const std::vector<Welford>& running_stats,
        const std::vector<struct ggml_tensor *> & v_output) {
    printf("%s: Finalizing mean...\n", __func__);
    
    for (size_t il = 0; il < running_stats.size(); ++il) {
        if (il >= v_output.size()) continue;
        
        struct ggml_tensor * ctrl_out = v_output[il];
        ggml_format_name(ctrl_out, "direction.%zu", il+1);
        
        std::vector<float> mean;
        running_stats[il].get_mean(mean);
        
        for (size_t ic = 0; ic < mean.size(); ++ic) {
            ggml_set_f32_1d(ctrl_out, ic, mean[ic]);
        }
        
        printf("%s: Done layer %d / %d (count: %ld)\n", __func__, 
               (int)il+1, (int)running_stats.size(), running_stats[il].count);
    }
}

}