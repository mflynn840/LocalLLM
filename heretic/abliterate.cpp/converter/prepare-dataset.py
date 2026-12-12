# unpack parquet into a line-by-line layout for llama.cpp
# with escaping the sequences

from transformers import AutoTokenizer
import argparse
from tqdm import tqdm

def load_data(path: str) -> list[str]:
    if path.endswith(".txt"):
        with open(path, "r", encoding='utf-8') as f:
            return f.readlines()
    elif path.endswith(".parquet"):
        import pandas as pd
        df = pd.read_parquet(path)
        data = df.get("text")
        if data is None:
            raise ValueError("No 'text' column found in parquet file")
        return data.tolist()
    elif path.endswith(".json"):
        import json
        with open(path, "r", encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("JSON data should be a list")
        return data
    elif path.endswith(".jsonl"):
        import json
        data = []
        with open(path, "r", encoding='utf-8') as f:
            for line in f:
                data.append(json.loads(line)['text'])
        return data
    else:
        raise ValueError("Unsupported file format")

def apply_chat(entry, tokenizer, postfix=""):

    return repr(tokenizer.apply_chat_template(
        [{"role": "user", "content": entry}],
        add_generation_prompt=True,
        tokenize=False,
    ) + postfix)[1:-1]

def main():
    args = argparse.ArgumentParser(description="Prepare abliteration dataset.")
    args.add_argument("--path_to_datafile", required=True, type=str, help="Path to source dataset or txt file.")
    args.add_argument("--hf_tokenizer", required=True, type=str, help="Path to the original full model repo in Huggingface format. Needed for the tokenizer.")
    args.add_argument("--out_txt_path", required=True, type=str, help="")
    args.add_argument("--postfix", default="", required=False, type=str, help="What to append to the assistant answer. May be useful to test the helpfulness of different tokens hidden states.")
    args = args.parse_args()

    datalist = load_data(args.path_to_datafile)
    tokenizer = AutoTokenizer.from_pretrained(args.hf_tokenizer)
    outpath = args.out_txt_path

    with open(outpath, "w", encoding='utf-8') as f:
        for line in tqdm(datalist, desc="Applying chat templates"):
            f.write(apply_chat(line, tokenizer, postfix=args.postfix) + "\n")

    print("Done!")

if __name__ == "__main__":
    main()
