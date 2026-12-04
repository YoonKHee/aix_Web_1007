# 기본 요청 - 초등학교 수업자료
# [Claude] → [OpenAI] 로 바꾼 버전
import os
from pathlib import Path
from dotenv import load_dotenv
import openai                      # [Claude] import anthropic
from openai import OpenAI          # [Claude] from anthropic import Anthropic

# 1. openai 키 불러오기
load_dotenv()

# 2. open ai 클라이언트 생성
api_key = os.getenv('open_api_key')
client = OpenAI(api_key=api_key)   # [Claude] Anthropic(api_key=api_key)

# 3. 검색어 입력
message1 = input('초등학교 수업자료 설명.>>')

# 4. openai 모델에 요청
try:
    # [Claude] client.messages.create(
    response = client.responses.create(
        model = 'gpt-5.6',                         # [Claude] 'claude-haiku-5-5'
        # [Claude] system = ...
        instructions = '당신은 초등학생 교사입니다.\
                [학습목표],[학습내용],[학습정리],[퀴즈] 순서로 알려주세요.',
        # [Claude] messages = [{'role':'user','content':message1}]
        input = message1,
        # [Claude] max_tokens = 700  (Claude는 필수 / OpenAI는 선택이라 생략)
    )
except openai.APIConnectionError as error:
    print(error) # 인터넷연결,프록시,방화벽 문제 등 확인
except openai.RateLimitError as error:          # [Claude] anthropic.RateLimitError
    print(error) # 짧은 시간의 요청량 또는 프로젝트 사용한도 확인
except openai.APIError as error:
    print(error) # 인증,권한,잘못된 요청 등 그 밖의 api 오류 확인
else:
    # 5. 출력 (에러가 없을 때만)
    # [Claude] ''.join(block.text for block in messages.content if block.type == 'text')
    result = response.output_text.strip()
    print('[응답]')
    print(result)
