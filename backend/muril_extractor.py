"""CPU-only ONNX Runtime wrapper for the compressed MuRIL Hinglish side-effect model.

Memory-safe for Render free tier (512 MB RAM):
- Uses only onnxruntime (CPU), tokenizers, and numpy (no torch, no transformers).
- Loads the model once at startup.
- Falls back cleanly to dictionary-only on any error, missing file, failed self-test,
  or slow prediction (> 3 seconds). Never raises into request handlers.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("sideeffect_radar.muril")

MODEL_DIR = Path(__file__).resolve().parent / "model"
SELF_TEST_TEXT = "combiflam ke baad chakkar aur ulti dono"
SELF_TEST_EXPECTED = {"Dizziness", "Vomiting"}
PREDICT_TIMEOUT_SECONDS = 3.0

# Mapping from MuRIL radar_config.json labels -> v2 standard side-effect terms.
# "No reaction" is handled separately as a boolean flag rather than a side-effect term.
LABEL_MAP: dict[str, str] = {
    "Abdominal discomfort": "Abdominal discomfort",
    "Abdominal pain": "Abdominal discomfort",
    "Bloating": "Bloating",
    "Diarrhoea": "Diarrhea",
    "Dizziness": "Dizziness",
    "Drowsiness": "Drowsiness",
    "Dry mouth": "Dry mouth",
    "Fatigue": "Fatigue / Weakness",
    "Headache": "Headache",
    "Heartburn": "Acidity / Heartburn",
    "Itching": "Itching",
    "Nausea": "Nausea",
    "Restlessness": "Restlessness",
    "Taste change": "Altered taste",
    "Vomiting": "Vomiting",
    "Weakness": "Fatigue / Weakness",
}
NO_REACTION_LABEL = "No reaction"


class MurilExtractor:
    def __init__(self, model_dir: Path = MODEL_DIR) -> None:
        self.model_dir = model_dir
        self.status: str = "off"
        self.load_time_seconds: float = 0.0
        self._session: Any = None
        self._tokenizer: Any = None
        self._id_map: Any = None
        self._np: Any = None
        self._labels: list[str] = []
        self._threshold: float = 0.85
        self._max_length: int = 128
        self._warned_predict: bool = False
        self._initialized: bool = False

    @property
    def available(self) -> bool:
        return self.status == "loaded" and self._session is not None

    def load(self) -> str:
        """Load the model once at startup. Safe to call repeatedly."""
        if self._initialized:
            return self.status
        self._initialized = True

        use_muril = os.environ.get("USE_MURIL", "1").strip().lower()
        if use_muril in ("0", "false", "no", "off"):
            self.status = "off"
            self.load_time_seconds = 0.0
            return self.status

        t0 = time.perf_counter()
        try:
            try:
                import numpy as np
                import onnxruntime as ort
                from tokenizers import Tokenizer
            except ImportError as exc:
                self.status = f"failed: missing package ({exc.name})"
                logger.warning("MuRIL disabled (%s). Using dictionary-only mode.", self.status)
                return self.status

            required = ("model_int8.onnx", "id_map.npy", "tokenizer.json", "radar_config.json")
            missing = [f for f in required if not (self.model_dir / f).is_file()]
            if missing:
                self.status = f"failed: missing {', '.join(missing)}"
                logger.warning("MuRIL disabled (%s). Using dictionary-only mode.", self.status)
                return self.status

            config_path = self.model_dir / "radar_config.json"
            with config_path.open("r", encoding="utf-8") as f:
                cfg = json.load(f)

            self._labels = list(cfg["labels"])
            self._threshold = float(cfg["threshold"])
            self._max_length = int(cfg["max_length"])

            tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
            pad_id = tokenizer.token_to_id("[PAD]")
            if pad_id is None:
                pad_id = 0
            tokenizer.enable_truncation(max_length=self._max_length)
            tokenizer.enable_padding(length=self._max_length, pad_id=int(pad_id), pad_token="[PAD]")

            id_map = np.load(str(self.model_dir / "id_map.npy"))

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 1
            opts.inter_op_num_threads = 1
            opts.enable_cpu_mem_arena = False

            session = ort.InferenceSession(
                str(self.model_dir / "model_int8.onnx"),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )

            self._np = np
            self._tokenizer = tokenizer
            self._id_map = id_map
            self._session = session

            # Startup self-test required by spec
            test_out = self._run_inference(SELF_TEST_TEXT)
            found_terms = {item["term"] for item in test_out["effects"]}
            if not SELF_TEST_EXPECTED.issubset(found_terms):
                self._session = None
                self.status = f"failed: self-test got {sorted(found_terms)}"
                logger.warning(
                    "MuRIL startup self-test failed (expected %s, got %s). Using dictionary-only mode.",
                    sorted(SELF_TEST_EXPECTED),
                    sorted(found_terms),
                )
                self.load_time_seconds = round(time.perf_counter() - t0, 3)
                return self.status

            self.status = "loaded"
            self.load_time_seconds = round(time.perf_counter() - t0, 3)
            logger.info("MuRIL ONNX model loaded and self-tested in %.3fs.", self.load_time_seconds)
            return self.status

        except Exception as exc:
            self._session = None
            short_reason = str(exc).splitlines()[0][:80]
            self.status = f"failed: {short_reason}"
            self.load_time_seconds = round(time.perf_counter() - t0, 3)
            logger.warning("MuRIL failed to load (%s). Using dictionary-only mode.", short_reason)
            return self.status

    def _run_inference(self, text: str) -> dict[str, Any]:
        np = self._np
        enc = self._tokenizer.encode(text)

        raw_ids = np.asarray(enc.ids, dtype=np.int64)
        input_ids = self._id_map[raw_ids].astype(np.int64).reshape(1, self._max_length)
        attention_mask = np.asarray(enc.attention_mask, dtype=np.int64).reshape(1, self._max_length)
        token_type_ids = np.asarray(enc.type_ids, dtype=np.int64).reshape(1, self._max_length)

        outputs = self._session.run(
            ["logits"],
            {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )
        logits = np.asarray(outputs[0][0], dtype=np.float64)
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits, -50.0, 50.0)))

        mapped_effects: dict[str, dict[str, Any]] = {}
        no_reaction = False
        no_reaction_conf: float | None = None

        for label, prob in zip(self._labels, probs.tolist()):
            if prob < self._threshold:
                continue
            conf = round(float(prob), 2)
            if label == NO_REACTION_LABEL:
                no_reaction = True
                no_reaction_conf = conf
                continue
            v2_term = LABEL_MAP.get(label)
            if not v2_term:
                continue
            prev = mapped_effects.get(v2_term)
            if prev is None or conf > prev["confidence"]:
                mapped_effects[v2_term] = {
                    "term": v2_term,
                    "confidence": conf,
                    "raw_label": label,
                }

        return {
            "effects": list(mapped_effects.values()),
            "no_reaction": no_reaction,
            "no_reaction_confidence": no_reaction_conf,
        }

    def predict(self, text: str) -> dict[str, Any] | None:
        """Run MuRIL on text. Returns None on fallback, error, or >3s timeout."""
        if not self.available:
            return None
        t0 = time.perf_counter()
        try:
            res = self._run_inference(text)
            elapsed = time.perf_counter() - t0
            if elapsed > PREDICT_TIMEOUT_SECONDS:
                if not self._warned_predict:
                    self._warned_predict = True
                    logger.warning(
                        "MuRIL prediction exceeded %.1fs (took %.2fs); falling back to dictionary for slow calls.",
                        PREDICT_TIMEOUT_SECONDS,
                        elapsed,
                    )
                return None
            return res
        except Exception as exc:
            if not self._warned_predict:
                self._warned_predict = True
                logger.warning("MuRIL prediction failed (%s); falling back to dictionary-only.", exc)
            return None


_instance = MurilExtractor()


def get_muril() -> MurilExtractor:
    return _instance


def init_muril() -> str:
    return _instance.load()


def reset_muril_for_test(model_dir: Path | None = None) -> MurilExtractor:
    """Create a fresh extractor instance (used by automated tests)."""
    global _instance
    _instance = MurilExtractor(model_dir=model_dir or MODEL_DIR)
    return _instance
