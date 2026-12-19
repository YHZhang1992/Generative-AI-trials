# Score synthetic forecast labels with a pretrained language model on CPU.
# Synthetic inputs only. Outputs go to a dedicated directory under the working directory.
# Run: python examples/atlas/language_prediction.py
# Requires: torch, transformers, safetensors.

# pip install "torch>=2.6" "transformers>=4.49,<5" safetensors
# First use downloads ~270 MB of weights. Optionally pass a local model folder.
# No inference service or API key. Text examples are generated in memory.
import csv
import random
import sys
from pathlib import Path
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

out = Path("atlas_language_prediction")
out.mkdir(exist_ok=True)
model_id = "HuggingFaceTB/SmolLM2-135M-Instruct"
revision = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
source = sys.argv[1] if len(sys.argv) > 1 else model_id
options = {"local_files_only": True} if source != model_id else {"revision": revision}
torch.set_num_threads(2)
tokenizer = AutoTokenizer.from_pretrained(source, **options)
model = AutoModelForCausalLM.from_pretrained(source, use_safetensors=True, **options).eval()
labels = [" up", " down"]
ids = [tokenizer.encode(k, add_special_tokens=False) for k in labels]
assert all(len(i) == 1 for i in ids)
label_tokens = [i[0] for i in ids]

@torch.inference_mode()
def predict(text):
    prompt = ("Prices will rise this month. Direction: up\n"
              "Orders will decrease next month. Direction: down\n"
              "Costs will grow next year. Direction: up\n"
              "Demand will fall next week. Direction: down\n" + text + " Direction:")
    tokens = tokenizer(prompt, return_tensors="pt").input_ids
    logits = model(input_ids=tokens).logits[0, -1, label_tokens]
    # Forced-choice probability conditional on the two labels, not calibrated confidence.
    return logits.softmax(dim=0)[0].item()

rng = random.Random(1729)
rows = []
for noun in ("sales", "demand", "revenue", "attendance", "traffic", "output"):
    for i, words in enumerate([["rise","grow","increase"],["fall","decline","decrease"]]):
        text = f"We expect {noun} to {rng.choice(words)} by {rng.randint(2,12)} percent."
        prob = predict(text)
        rows.append((text, labels[i].strip(), "up" if prob >= .5 else "down", prob))
with (out/"predictions.csv").open("w", newline="", encoding="utf8") as f:
    w = csv.writer(f)
    w.writerow(["synthetic_text","truth","prediction","p_up_given_up_or_down"])
    w.writerows(rows)
accuracy = sum(y == p for _,y,p,_ in rows)/len(rows)
brier = sum((float(y == "up") - prob)**2 for _,y,_,prob in rows)/len(rows)
assert 0 <= brier <= 1
print(f"{model_id}  n={len(rows)}  accuracy={accuracy:.3f}  baseline=0.5  Brier={brier:.3f}")

