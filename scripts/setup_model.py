"""Make the laptop's note-writing model from a model in the Ollama library.

    .venv\\Scripts\\python.exe scripts\\setup_model.py

The library models carry a vision/audio projector that takes about 1 GB of GPU memory and is never
used here. This makes a text-only copy of Gemma 4 E4B with every layer on the GPU, which is about
twice as fast on a 4 GB GTX 1650. Needs Ollama installed and running; the base model is downloaded
if it is missing. If it runs out of GPU memory, use --gpu-layers auto.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clinicalm.llm import BASE_MODEL, DEFAULT_MODEL  # noqa: E402


def ollama_exe():
    exe = shutil.which("ollama")
    if exe:
        return exe
    exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if exe.exists():
        return str(exe)
    sys.exit("Ollama is not installed. Get it from https://ollama.com/download "
             "(Windows: winget install Ollama.Ollama).")


def text_only(modelfile, gpu_layers):
    """Keep the first FROM (the language model), drop the projector, set the GPU layer count."""
    lines, seen_from = [], False
    for line in modelfile.splitlines():
        if line.startswith("FROM "):
            if seen_from:
                continue
            seen_from = True
        if line.startswith("PARAMETER num_gpu "):
            continue
        lines.append(line)
    if gpu_layers is not None:
        lines.append(f"PARAMETER num_gpu {gpu_layers}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE_MODEL)
    ap.add_argument("--name", default=DEFAULT_MODEL)
    ap.add_argument("--gpu-layers", default="99",
                    help="layers to put on the GPU (99 = all); 'auto' lets Ollama split the model, "
                         "for a model that does not fit")
    args = ap.parse_args()
    exe = ollama_exe()

    def run(*cmd, **kw):
        return subprocess.run([exe, *cmd], check=True, encoding="utf-8", **kw)

    run("pull", args.base)
    modelfile = run("show", "--modelfile", args.base, capture_output=True).stdout
    layers = None if args.gpu_layers == "auto" else int(args.gpu_layers)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Modelfile"
        path.write_text(text_only(modelfile, layers), encoding="utf-8")
        run("create", args.name, "-f", str(path))
    print(f"\nReady: {args.name} (from {args.base})")


if __name__ == "__main__":
    main()
