"""LoRA fine-tune Qwen3.5 for long-form PubMed article summarization.

Uses a bounded streaming sample by default so the run fits a single RTX 3060.
The output is a merged Q4_K_M GGUF that can be loaded by Ollama if the installed
Ollama/llama.cpp build supports the Qwen3.5 text architecture.
"""
import argparse
from pathlib import Path


SYSTEM_PROMPT = (
    "Summarize the biomedical research article accurately and concisely. "
    "Preserve the study purpose, methods, main findings, and limitations. "
    "Do not add facts that are absent from the article."
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', default='unsloth/Qwen3.5-4B')
    parser.add_argument('--dataset-config', choices=['document', 'section'], default='document')
    parser.add_argument('--train-samples', type=int, default=3000)
    parser.add_argument('--validation-samples', type=int, default=200)
    parser.add_argument('--max-seq-length', type=int, default=2048)
    parser.add_argument('--max-steps', type=int, default=1000)
    parser.add_argument('--output-dir', default='backend/training/output/pubmed-qwen35-4b')
    args = parser.parse_args()

    # Import after argument parsing so --help works without training packages.
    import torch
    from datasets import Dataset, load_dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    if not torch.cuda.is_available():
        raise SystemExit('CUDA is unavailable. Run this on the host with its NVIDIA driver visible.')
    print(f"Training on {torch.cuda.get_device_name(0)} ({torch.cuda.get_device_properties(0).total_memory // 1024**3} GiB VRAM)")

    def take_rows(split, limit):
        stream = load_dataset('ccdv/pubmed-summarization', args.dataset_config, split=split, streaming=True)
        rows = []
        for row in stream.take(limit):
            article, abstract = row.get('article', '').strip(), row.get('abstract', '').strip()
            if article and abstract:
                rows.append({'article': article, 'abstract': abstract})
        if not rows:
            raise RuntimeError(f'No usable rows loaded from {split}.')
        print(f'Loaded {len(rows)} {split} rows')
        return Dataset.from_list(rows)

    train_data = take_rows('train', args.train_samples)
    validation_data = take_rows('validation', args.validation_samples)

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.model,
        max_seq_length=args.max_seq_length,
        load_in_4bit=False,
        load_in_16bit=True,
        full_finetuning=False,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=8,
        target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'],
        lora_alpha=16,
        lora_dropout=0,
        bias='none',
        use_gradient_checkpointing='unsloth',
        random_state=3407,
        max_seq_length=args.max_seq_length,
    )

    def format_rows(batch):
        texts = []
        for article, abstract in zip(batch['article'], batch['abstract']):
            # Keep room for the target abstract and chat-template tokens so
            # truncation never silently removes the answer from the example.
            article_ids = tokenizer(article, add_special_tokens=False)['input_ids']
            abstract_ids = tokenizer(abstract, add_special_tokens=False)['input_ids'][:512]
            article_budget = max(256, args.max_seq_length - 640)
            article = tokenizer.decode(article_ids[:article_budget], skip_special_tokens=True)
            abstract = tokenizer.decode(abstract_ids, skip_special_tokens=True)
            messages = [
                {'role': 'system', 'content': SYSTEM_PROMPT},
                {'role': 'user', 'content': f'Article:\n{article}'},
                {'role': 'assistant', 'content': abstract},
            ]
            texts.append(tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False))
        return {'text': texts}

    train_data = train_data.map(format_rows, batched=True, remove_columns=train_data.column_names)
    validation_data = validation_data.map(format_rows, batched=True, remove_columns=validation_data.column_names)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_data,
        eval_dataset=validation_data,
        args=SFTConfig(
            output_dir=str(output_dir / 'checkpoints'),
            dataset_text_field='text',
            max_seq_length=args.max_seq_length,
            per_device_train_batch_size=1,
            per_device_eval_batch_size=1,
            gradient_accumulation_steps=8,
            gradient_checkpointing=True,
            learning_rate=1e-4,
            num_train_epochs=1,
            max_steps=args.max_steps,
            warmup_steps=25,
            logging_steps=10,
            eval_strategy='steps',
            eval_steps=200,
            save_strategy='steps',
            save_steps=200,
            save_total_limit=2,
            fp16=True,
            bf16=False,
            optim='adamw_8bit',
            packing=False,
            report_to='none',
            seed=3407,
        ),
    )
    trainer.train()
    model.save_pretrained(str(output_dir / 'adapter'))
    tokenizer.save_pretrained(str(output_dir / 'adapter'))
    print('Saved LoRA adapter:', output_dir / 'adapter')
    print('Exporting merged Q4_K_M GGUF...')
    model.save_pretrained_gguf(str(output_dir / 'gguf'), tokenizer, quantization_method='q4_k_m')
    print('Done. GGUF export:', output_dir / 'gguf')


if __name__ == '__main__':
    main()
