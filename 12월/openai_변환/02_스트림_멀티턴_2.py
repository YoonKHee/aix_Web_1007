# 멀티턴 + 스트리밍 - 재료로 요리 추천
# [Claude] → [OpenAI] 로 바꾼 버전
import os
import openai                      # [Claude] import anthropic
from openai import OpenAI          # [Claude] from anthropic import Anthropic
from pathlib import Path
from dotenv import load_dotenv
import sys
import time

# 1.파일 불러오기
load_dotenv()
api_key = os.getenv('open_api_key')
# print(api_key)                   # 키 출력 금지

# 2. 클라이언트 객체설정
client = OpenAI(api_key=api_key)

# 3. 입력
in_message = input('재료를 입력하세요(당근,양파)>>')

# 4. 실행
started_time = time.perf_counter() # 시간생성 - 시작시간
first_delta_at = None # 첫번째 응답이 온 시간 저장

# 스트리밍 방식에서 저장
pieces:list[str] = [] # 한 번 답변의 글자 조각
completed_reponse = None # 최종 응답 저장, 마지막에 완료되었다는 정보를 보내주면 저장

# [Claude] history:list[dict] = []  → 대화 기록을 직접 들고 다님
# [OpenAI] 필요 없음 → 서버가 기억하고, previous_response_id 로 이어감

ASSISTANT_SYSTEM = '''
당신은 요리 전문가 입니다. 재료에 맞는 요리를 추천하고, 레시피를 단계별로 짧고 간단하게 알려주세요.
요리제목, 재료, 조리시간, 조리방법, 대체 재료안내  등으로 알려주세요
'''

#-------------------------------------------------------------------------------------------
# [Claude] def create_trun(user_input:str):
def create_trun(user_input:str, previous_id:str|None):
    global started_time, first_delta_at, pieces, completed_reponse
    started_time = time.perf_counter()             # 턴마다 초기화
    first_delta_at = None
    pieces = []

    request_option = {
        'model':'gpt-5.6',                         # [Claude] 'claude-haiku-5-5'
        'instructions':ASSISTANT_SYSTEM,           # [Claude] 'system'
        'input':user_input,                        # [Claude] 'messages':history (전체 기록)
        # [Claude] 'max_tokens':2000 (필수) → OpenAI는 생략 가능
    }
    if previous_id:                                # 두 번째 턴부터: 앞 대화 이어가기
        request_option['previous_response_id'] = previous_id

    try:
        stream = client.responses.create(**request_option, stream=True)
        for event in stream:
            # [Claude] event.type == 'content_block_delta' and event.delta.type == 'text_delta'
            if event.type == 'response.output_text.delta':
                if first_delta_at is None:
                    first_delta_at = time.perf_counter()
                pieces.append(event.delta)         # [Claude] event.delta.text
                print(event.delta, end='', flush=True)
            # [Claude] event.type == 'message_delta'
            elif event.type == 'response.completed':
                completed_reponse = event.response # 최종 응답 (id, usage 등)
    except openai.APIError as e:
        print('에러코드:',e)
        sys.exit()

    answer = ''.join(pieces).strip()
    if not answer:
        raise RuntimeError('응답이 없습니다.')

    # [Claude] history.append({'role':'assistant','content':answer}) → OpenAI는 필요 없음

    ended_time = time.perf_counter()
    print(f'\n\n(첫 글자 {first_delta_at - started_time:.2f}초 / 전체 {ended_time - started_time:.2f}초)')

    # [Claude] completed_reponse.delta.stop_reason == 'max_tokens'
    if completed_reponse and completed_reponse.status == 'incomplete':
        print('(답변이 잘렸습니다.)')

    return completed_reponse.id if completed_reponse else None   # 다음 턴에 넘길 id


# 함수 호출 + 반복
print('[응답]')
previous_id = create_trun(in_message, None)

while True:
    in_message = input('\n추가 질문 (종료: q) >> ').strip()
    if in_message.lower() == 'q':
        break
    print('[응답]')
    previous_id = create_trun(in_message, previous_id)
