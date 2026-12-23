"""Run the note-writing LLM, on either of two backends.

* Ollama (default): a small quantised model served on this machine. The default, Gemma 4 E4B, fits
  a 4 GB GPU once its vision and audio part is removed (scripts/setup_model.py).
* Hugging Face transformers: the original Qwen3-8B / Qwen3-32B setup on the RTX 5090, which made
  silver_v1. torch and transformers are imported only when this backend is used.

Both have generate(prompts), which yields one reply per prompt, in order.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_MODEL = "gemma4:e4b-it-qat"        # in the Ollama library (Gemma 4 E4B, 4-bit, Apache 2.0)
DEFAULT_MODEL = "clinicalm-gemma4:e4b"  # text-only copy made by scripts/setup_model.py
OLLAMA_URL = os.environ.get("CLINICALM_OLLAMA_URL", "http://127.0.0.1:11434")
MAX_NEW_TOKENS = 1200
TEMPERATURE = 0.7
TOP_P = 0.9
CONTEXT = 4096  # prompt (under 2,000 tokens) + reply


class ModelError(RuntimeError):
    pass


class OllamaModel:
    def __init__(self, name, seed=42, url=OLLAMA_URL, timeout=900):
        self.name, self.seed, self.url, self.timeout = name, seed, url.rstrip("/"), timeout
        self.tokens, self.seconds, self.sent = 0, 0.0, 0
        # No proxy: the server is on this machine.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._post("/api/show", {"model": name})  # fail now, before any output file is touched

    def _post(self, path, body):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code == 404:
                fix = ("python scripts/setup_model.py" if self.name == DEFAULT_MODEL
                       else f"ollama pull {self.name}")
                raise ModelError(f"Ollama has no model {self.name!r}. Run: {fix}") from e
            raise ModelError(f"Ollama error {e.code}: {detail}") from e
        except urllib.error.URLError as e:
            raise ModelError(f"Ollama is not reachable at {self.url}. Start the Ollama app "
                             f"(or run: ollama serve). {e.reason}") from e

    def request(self, prompt):
        self.sent += 1
        return {
            "model": self.name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "options": {
                "temperature": TEMPERATURE, "top_p": TOP_P, "num_predict": MAX_NEW_TOKENS,
                "num_ctx": CONTEXT, "seed": self.seed + self.sent,
                # Tags repeat on every line, so any repetition penalty from the model's own
                # defaults would push it to drop or misspell them.
                "repeat_penalty": 1.0, "presence_penalty": 0.0, "frequency_penalty": 0.0,
            },
        }

    def generate(self, prompts):
        for prompt in prompts:
            r = self._post("/api/chat", self.request(prompt))
            self.tokens += r.get("eval_count", 0)
            self.seconds += r.get("eval_duration", 0) / 1e9
            yield r["message"]["content"].strip()


class HFModel:
    def __init__(self, path, four_bit=False):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        self.name, self.torch = str(path), torch
        self.tok = AutoTokenizer.from_pretrained(path, padding_side="left")
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                   bnb_4bit_compute_dtype=torch.bfloat16) if four_bit else None
        self.model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16,
                                                          device_map="cuda", quantization_config=quant)

    def generate(self, prompts):
        chats = [self.tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False,
                                              add_generation_prompt=True, enable_thinking=False)
                 for p in prompts]
        enc = self.tok(chats, return_tensors="pt", padding=True).to("cuda")
        with self.torch.no_grad():
            gen = self.model.generate(**enc, max_new_tokens=MAX_NEW_TOKENS, do_sample=True,
                                      temperature=TEMPERATURE, top_p=TOP_P)
        for g in gen[:, enc["input_ids"].shape[1]:]:
            yield self.tok.decode(g, skip_special_tokens=True).strip()


def backend_for(model, four_bit=False):
    """"hf" for a local model folder (or --4bit), otherwise "ollama" (a tag such as gemma4:e4b-it-qat)."""
    is_dir = Path(model).is_dir() or (ROOT / model).is_dir()
    return "hf" if four_bit or is_dir else "ollama"


def load_model(model=DEFAULT_MODEL, four_bit=False, backend="auto", seed=42):
    if backend == "auto":
        backend = backend_for(model, four_bit)
    if backend == "hf":
        path = model if Path(model).is_dir() or not (ROOT / model).is_dir() else str(ROOT / model)
        return HFModel(path, four_bit)
    return OllamaModel(model, seed=seed)
