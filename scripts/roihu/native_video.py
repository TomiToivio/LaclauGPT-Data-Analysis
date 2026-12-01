"""Run native Qwen3-VL video inference in the dedicated CSC vLLM environment."""

import json
import sys
from pathlib import Path


def main():
    from qwen_vl_utils import process_vision_info
    from transformers import AutoProcessor
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    request = json.loads(Path(sys.argv[1]).read_text())
    model = request["model"]
    messages = [
        {"role": "system", "content": request["system"]},
        {
            "role": "user",
            "content": [
                {
                    "type": "video",
                    "video": Path(request["video"]).as_uri(),
                    "min_pixels": 4 * 32 * 32,
                    "max_pixels": 256 * 32 * 32,
                    "total_pixels": 20480 * 32 * 32,
                },
                {"type": "text", "text": request["user"]},
            ],
        },
    ]
    processor = AutoProcessor.from_pretrained(model, trust_remote_code=True)
    prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    _, videos, kwargs = process_vision_info(
        messages, image_patch_size=16, return_video_kwargs=True, return_video_metadata=True
    )
    kwargs["cap_pixels_per_frame"] = True
    engine = LLM(
        model=model,
        limit_mm_per_prompt={"video": 1},
        gpu_memory_utilization=0.85,
        max_model_len=32768,
        trust_remote_code=True,
    )
    sampling = SamplingParams(
        temperature=0.1,
        top_p=0.8,
        top_k=20,
        repetition_penalty=1.12,
        presence_penalty=0.0,
        max_tokens=request["max_tokens"],
        structured_outputs=StructuredOutputsParams(json=request["schema"]),
    )
    result = engine.generate(
        [
            {
                "prompt": prompt,
                "multi_modal_data": {"video": list(videos)},
                "mm_processor_kwargs": kwargs,
            }
        ],
        sampling,
    )[0].outputs[0]
    Path(sys.argv[2]).write_text(
        json.dumps(
            {
                "text": result.text,
                "finish_reason": result.finish_reason,
            }
        )
    )


if __name__ == "__main__":
    main()
