# We probably want to keep this step quite descriptive? Maybe leave detailed visual to frame step and speech to transcript?
import os
import base64
from pathlib import Path
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url=os.environ["DASHSCOPE_BASE_URL"],
)

video = base64.b64encode(
    Path("test.mp4").read_bytes()
).decode("ascii")

system_prompt = {
    "role": "system",
    "content": f'''
### System Prompt
You are a political scientist analyzing political social media videos.
Describe the video chronologically. Present timestamps for each significant event.
Transcribe the spoken content accurately. Include any relevant non-verbal cues. Note presence of significant visual elements, text and symbols.
Describe the actions, interactions, and behaviors of the subjects in the video. Describe the persons in detail, including their appearance, expressions, and any notable characteristics.
Pay special attention to political or ideological symbols, messages, and cues present in the video.
'''
}

response = client.chat.completions.create(
    model="qwen3.8-flash",
    messages=[
        system_prompt,
        {
            "role": "user",
            "content": [
                {
                    "type": "video_url",
                    "video_url": {
                        "url": f"data:video/mp4;base64,{video}"
                    },
                },
                {
                    "type": "text",
                    "text": "Describe this video chronologically."
                }
            ],
        }
    ],
    max_tokens=2048,
)
result = response.choices[0].message.content
print(result)
# Save the result to a file
with open("result.txt", "w", encoding="utf-8") as f:
    f.write(result)
print(response.usage)

