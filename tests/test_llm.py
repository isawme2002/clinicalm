from clinicalm.llm import DEFAULT_MODEL, OllamaModel, backend_for


def test_backend_choice():
    assert backend_for(DEFAULT_MODEL) == "ollama"
    assert backend_for("gemma4:e4b-it-qat") == "ollama"
    assert backend_for("clinicalm") == "hf"  # an existing folder under the repo
    assert backend_for("models/Qwen3-32B", four_bit=True) == "hf"


def test_ollama_request(monkeypatch):
    sent = []

    def post(self, path, body):
        sent.append((path, body))
        return {"message": {"content": " note \n"}, "eval_count": 10, "eval_duration": 2e9}

    monkeypatch.setattr(OllamaModel, "_post", post)
    llm = OllamaModel("m", seed=7)
    assert list(llm.generate(["a", "b"])) == ["note", "note"]
    assert (llm.tokens, llm.seconds) == (20, 4.0)
    (_, first), (_, second) = sent[1:]  # sent[0] is the start-up model check
    assert first["think"] is False and first["messages"][0]["content"] == "a"
    assert first["options"]["repeat_penalty"] == 1.0
    assert (first["options"]["seed"], second["options"]["seed"]) == (8, 9)


def test_text_only_modelfile():
    from scripts.setup_model import text_only

    made = text_only("FROM weights\nFROM projector\nRENDERER gemma4\nPARAMETER num_gpu 5\n", 99)
    assert made == "FROM weights\nRENDERER gemma4\nPARAMETER num_gpu 99\n"
    assert "num_gpu" not in text_only("FROM weights\n", None)
