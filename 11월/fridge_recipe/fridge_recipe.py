"""냉장고 재료로 요리 추천 (Claude API 실시간 스트리밍)

실행 방법
1. pip install -r requirements.txt
2. .env 파일에 ANTHROPIC_API_KEY=... 입력
3. python fridge_recipe.py
"""

import os
import re
import sys

import anthropic
from dotenv import load_dotenv

# ===== 설정 =====
MODEL = "claude-opus-5-5"
MAX_TOKENS = 64000
EFFORT = "low"          # low / medium / high : 높을수록 신중하지만 느림
MIN_INGREDIENTS = 2

SYSTEM_PROMPT = """당신은 집밥 요리 전문가입니다.
사용자가 냉장고에 있는 재료를 알려주면, 그 재료를 최대한 활용한 요리를 추천합니다.

규칙
- 요리 3가지를 추천합니다.
- 각 요리마다 다음 순서로 작성합니다.
  1) 요리 이름과 한 줄 소개
  2) 난이도(쉬움/보통/어려움)와 조리 시간
  3) 사용하는 냉장고 재료 / 추가로 필요한 재료 (소금, 간장, 식용유 같은 기본 양념은 있다고 가정)
  4) 만드는 순서 (번호를 매겨 간단히)
- 입력된 재료를 가장 많이 쓰는 요리를 먼저 소개합니다.
- 음식이 아닌 것이 섞여 있으면 그 항목은 빼고 추천하고, 뺀 이유를 짧게 알려줍니다.
- 한국어로, 읽기 쉽게 답합니다.
이후 사용자가 추가 질문(다른 요리, 자세한 레시피, 재료 대체 등)을 하면 앞의 대화를 이어서 답합니다."""


def load_client():
    """.env 에서 API 키를 읽어 클라이언트를 만듭니다."""
    load_dotenv()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("[오류] .env 파일에 ANTHROPIC_API_KEY 가 없습니다.")
        print("       .env.example 을 복사해서 .env 를 만들고 키를 넣어주세요.")
        sys.exit(1)
    return anthropic.Anthropic(api_key=api_key)


def parse_ingredients(text):
    """쉼표, 공백, 슬래시로 구분된 재료를 리스트로 만듭니다 (중복 제거)."""
    items = [x.strip() for x in re.split(r"[,\s/、，]+", text) if x.strip()]
    return list(dict.fromkeys(items))


def ask_ingredients():
    """재료를 2개 이상 입력받을 때까지 반복합니다."""
    while True:
        text = input(f"\n냉장고 재료를 입력하세요 ({MIN_INGREDIENTS}개 이상, 쉼표로 구분 / 종료: q)\n> ").strip()
        if text.lower() in ("q", "quit", "exit", "종료"):
            return None
        items = parse_ingredients(text)
        if len(items) >= MIN_INGREDIENTS:
            return items
        print(f"[알림] 재료를 {MIN_INGREDIENTS}개 이상 입력해주세요. (현재 {len(items)}개)")


def stream_reply(client, messages):
    """Claude 응답을 실시간으로 출력하고, 완성된 메시지를 돌려줍니다."""
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=messages,
        output_config={"effort": EFFORT},
        # 안전 정책으로 거절될 경우 서버가 다른 모델로 자동 재시도
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
        message = stream.get_final_message()
    print()

    if message.stop_reason == "refusal":
        print("\n[알림] 이 요청에는 답변할 수 없습니다. 재료를 바꿔 다시 입력해주세요.")
    elif message.stop_reason == "max_tokens":
        print("\n[알림] 답변이 길어 중간에 끊겼습니다.")
    return message


def chat_once(client, messages):
    """API 호출 + 오류 처리. 성공하면 True."""
    try:
        message = stream_reply(client, messages)
    except anthropic.AuthenticationError:
        print("\n[오류] API 키가 올바르지 않습니다. .env 의 ANTHROPIC_API_KEY 를 확인하세요.")
        sys.exit(1)
    except anthropic.RateLimitError:
        print("\n[오류] 요청이 너무 많습니다. 잠시 후 다시 시도하세요.")
        return False
    except anthropic.APIStatusError as e:
        print(f"\n[오류] API 오류 ({e.status_code}): {e.message}")
        return False
    except anthropic.APIConnectionError:
        print("\n[오류] 인터넷 연결을 확인하세요.")
        return False

    if message.stop_reason == "refusal":
        return False
    # 다음 질문에서 대화를 이어가도록 응답 전체를 기록
    messages.append({"role": "assistant", "content": message.content})
    return True


def main():
    client = load_client()
    print("=" * 50)
    print(" 🧊 냉장고 재료 요리 추천기 (Claude)")
    print("=" * 50)

    while True:
        items = ask_ingredients()
        if items is None:
            break

        print(f"\n입력한 재료: {', '.join(items)}\n")
        print("-" * 50)
        messages = [{
            "role": "user",
            "content": f"냉장고에 있는 재료: {', '.join(items)}\n이 재료로 만들 수 있는 요리를 추천해줘.",
        }]
        if not chat_once(client, messages):
            continue

        # 추가 질문 (같은 재료로 대화 이어가기)
        while True:
            print("-" * 50)
            follow = input("\n추가 질문 (예: 2번 자세히 / 다른 요리) | 새 재료: n | 종료: q\n> ").strip()
            if follow.lower() in ("q", "quit", "exit", "종료"):
                print("이용해주셔서 감사합니다!")
                return
            if follow.lower() in ("n", "new", "새재료", ""):
                break
            messages.append({"role": "user", "content": follow})
            print()
            if not chat_once(client, messages):
                messages.pop()  # 실패한 질문은 기록에서 제거

    print("이용해주셔서 감사합니다!")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n종료합니다.")
