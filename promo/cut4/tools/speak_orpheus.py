"""Speaks lines with Orpheus (canopylabs, Apache 2.0), an open speech model, on a machine with a GPU:

    python speak_orpheus.py lines.json out_folder

lines.json is a list of {"name": ..., "voice": ..., "text": ..., "takes": n}. Each take is written as
out_folder/<name>_<take>.wav at 24 kHz. The prompt format, the sampling settings and the way tokens become sound
follow the model's own reference code (orpheus_tts/engine_class.py and decoder.py)."""

import json
import sys
from pathlib import Path

import soundfile
import torch
from snac import SNAC
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL, CODEC = "unsloth/orpheus-3b-0.1-ft", "hubertsiuzdak/snac_24khz"
START, END = [128259], [128009, 128260, 128261, 128257]
SPEECH_ENDS, FIRST_CODE, BOOK = 128258, 128266, 4096


def codes_of(tokens: list[int]) -> list[torch.Tensor]:
    """Seven tokens a frame, as the three code books the codec wants: 1, 2 and 4 codes a frame."""
    codes = [token - FIRST_CODE - (index % 7) * BOOK for index, token in enumerate(tokens)]
    frames = [codes[index : index + 7] for index in range(0, len(codes) - 6, 7)]
    frames = [frame for frame in frames if all(0 <= code < BOOK for code in frame)]
    coarse = [frame[0] for frame in frames]
    middle = [code for frame in frames for code in (frame[1], frame[4])]
    fine = [code for frame in frames for code in (frame[2], frame[3], frame[5], frame[6])]
    return [torch.tensor([book], dtype=torch.int32, device="cuda") for book in (coarse, middle, fine)]


def main() -> None:
    lines, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16).to("cuda").eval()
    codec = SNAC.from_pretrained(CODEC).to("cuda").eval()
    for line in lines:
        said = tokenizer(f'{line["voice"]}: {line["text"]}', return_tensors="pt").input_ids[0].tolist()
        prompt = torch.tensor([START + said + END], device="cuda")
        for take in range(line.get("takes", 1)):
            torch.manual_seed(1000 + take)
            with torch.inference_mode():
                made = model.generate(prompt, max_new_tokens=3600, do_sample=True, temperature=0.6, top_p=0.8, repetition_penalty=1.3, eos_token_id=SPEECH_ENDS, pad_token_id=SPEECH_ENDS)
                tokens = [token for token in made[0, prompt.shape[1] :].tolist() if token >= FIRST_CODE]
                sound = codec.decode(codes_of(tokens))[0, 0].float().cpu().numpy()
            target = out / f'{line["name"]}_{take}.wav'
            soundfile.write(target, sound, 24000)
            print(f"{target.name}: {len(sound) / 24000:.2f} s from {len(tokens)} tokens", flush=True)


if __name__ == "__main__":
    main()
