# 이미지분석 - 이미지를 업로드 해서 어떤 이미지인지 분석하는 프로그램 구현
# [Claude] → [OpenAI] 로 바꾼 버전
import os
import time
from pathlib import Path
from dotenv import load_dotenv
import openai                      # [Claude] import anthropic
from openai import OpenAI          # [Claude] from anthropic import Anthropic
import sys
#---------------------------------------
import base64 # 코드로 변환하는것
from urllib.parse import urlparse # url 분리

# 1. 파일 불러오기
load_dotenv()
api_key=os.getenv('open_api_key')

# 2. client 생성
client = OpenAI(api_key=api_key)

# ----------------------------------------------------------------
# 설정
MODEL = 'gpt-5.6'                                   # [Claude] 'claude-haiku-5-5'
LAB_DIR = Path(__file__).resolve().parent
allowed_effort = {'low','medium','high'}            # 추론수준
allowed_details = {'auto','low','high','original'}  # 이미지 분석 세부수준 ([Claude]에는 없던 옵션)
max_image_bytes = 10*1024*1024                      # 10MB ([Claude] 5MB)

system_instructions = ''' “당신은 중고등학교 과학 관찰 활동을 돕는 조교입니다. ”
                        “이미지에서 보이지 않는 내용이나 사람의 신원, 감정, 건강 상태 같은 “
                        “민감한 속성을 추측하지 않습니다." '''

analysis_prompt = '''
이미지를 다음 형식으로 분석해 주세요.
[관찰 사실]
- 화면에서 직접 확인되는 대상, 색상, 모양, 위치, 상태만 작성합니다.
[가능한 해석]
- 관찰 사실에 근거한 해석만 작성하고 확정적인 표현을 피합니다.
[추가 확인]
- 더 정확한 판단에 필요한 정보나 촬영 조건을 질문으로 작성합니다.

흐리거나 가려져 확인할 수 없는 내용은 ‘확인 어려움’이라고 표시해 주세요.
'''.strip()

# ----------------------------------------------------------------
# api 응답 추론토큰 사용량 체크
def extract_reasoning_token(response:object) -> int:
    usage = getattr(response,'usage',None)
    output_details = getattr(usage,'output_tokens_details',None)   # response → usage 안에 있음
    return getattr(output_details,'reasoning_tokens',0) or 0

# 입력된 url 체크
def validate_web_url(image_url:str)-> str:
    cleaned_url = image_url.strip()
    if any(character.isspace() for character in cleaned_url):
        raise ValueError('URL에는 공백을 포함할 수 없습니다.')
    parsed = urlparse(cleaned_url)
    if parsed.scheme not in {'http','https'} or not parsed.netloc:
        raise ValueError('http,https로 시작하는 URL 주소를 입력하세요')
    return cleaned_url

# 입력정보 : 로컬이미지 경로 체크
def resolve_local_path(raw_path:str) -> Path:
    cleaned_path = raw_path.strip().strip('"')
    candidate = Path(cleaned_path).expanduser() # 실제 경로로 변환
    if not candidate.is_absolute():             # 절대경로인지 확인
        candidate = LAB_DIR / candidate
    return candidate.resolve()

# 이미지 파일 형식 체크
def detect_image_mime(image_bytes:bytes) -> str:
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return 'image/jpeg'                     # OpenAI는 image/jpg도 되지만 jpeg가 표준
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return 'image/png'
    if len(image_bytes) >=12 and image_bytes.startswith(b'RIFF') and image_bytes[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('실제 형식이 jpg,png,webp가 아닙니다 제대로 된 이미지를 등록해주세요')

def to_data_url(image_path:Path) -> str:
    image_size = image_path.stat().st_size
    if image_size ==0:
        raise ValueError('빈 이미지 입니다.')
    if image_size > max_image_bytes:
        raise ValueError('최대 이미지 크기는 10MB입니다')
    image_byte = image_path.read_bytes()
    mime_type = detect_image_mime(image_byte)
    encoded = base64.b64encode(image_byte).decode('ascii')
    return f'data:{mime_type};base64,{encoded}'

# ----------------------------------------------------------------
# 모델 정보 전달 - open ai 전달
def analyze_image(image_source:str, effort:str, detail:str):
    started_at = time.perf_counter()

    # [Claude] data url을 잘라서 {'type':'image','source':{'type':'base64',...}} 블록으로 바꿈
    # [OpenAI] url이든 data url이든 image_url에 그대로 넣음 → 변환 코드 필요 없음
    response = client.responses.create(       # [Claude] client.messages.create(
        model = MODEL,
        reasoning={'effort':effort},           # [Claude] output_config={'effort':effort}
        instructions = system_instructions,    # [Claude] system =
        input = [{                             # [Claude] messages =
                'role':'user',
                'content':[{'type':'input_text','text':analysis_prompt},
                            {'type':'input_image',
                            'image_url':image_source,
                            'detail':detail, # 이미지 분석 세부수준
                            },],
            },],
        store = False,  # 서버에 대화 저장 안 함
        # [Claude] max_tokens = 8000 (필수) → OpenAI는 생략
    )

    elapsed = time.perf_counter() - started_at

    # 정상종료가 되지 않았으면 에러처리
    # [Claude] if response.stop_reason not in ('end_turn','stop_sequence'):
    if response.status != 'completed':
        raise RuntimeError(f'응답이 완료되지 않았습니다.:{response.status}')

    # [Claude] ''.join(block.text for block in response.content if block.type == 'text')
    result = response.output_text.strip()
    if not result:
        raise RuntimeError('응답결과 내용이 없습니다.')

    # [Claude] 추론토큰이 따로 없어서 output_tokens로 대신함
    reasoning_tokens = extract_reasoning_token(response)
    return result, elapsed, reasoning_tokens

# ----------------------------------------------------------------
# 프로그램 시작
def main() -> None:
    try:
        mode = input('입력방식을 선택하세요.(url/file):').strip().lower()
        effort = input('추론수준을 선택하세요.(low,medium.high, 기본 medium):').strip().lower()
        detail = input('세부수준을 선택하세요.(auto/low/high/original, 기본 high)').strip().lower()
        effort = effort or 'medium'
        detail = detail or 'high'

        if effort not in allowed_effort:
            raise ValueError(f'추론수준은 {allowed_effort} 중 하나여야 합니다')
        if detail not in allowed_details:
            raise ValueError(f'세부수준은 {allowed_details} 중 하나여야 합니다')

        # 이미지 링크 입력/ url 또는 file
        if mode == 'url':
            image_source = validate_web_url(input('이미지 url 입력:'))
        elif mode == 'file':
            image_path = resolve_local_path(input('로컬 이미지 경로 입력:'))
            image_source = to_data_url(image_path)
        else:
            raise ValueError('입력방식은 url 또는 file 만 가능합니다')

        # 모델전달 - openai 데이터 전달 / 분석결과,경과시간,사용토큰수
        result,elapsed,reasoning_tokens = analyze_image(
            image_source=image_source,
            effort=effort,
            detail=detail,
        )
        print()
        print('[분석결과]')
        print(result)
        print('[추론수준]')
        print(effort)
        print('[이미지 세부수준]')
        print(detail)
        print('[소요시간]')
        print(f'{elapsed:.2f}초')
        print('[추론토큰]')
        print(reasoning_tokens)

    except openai.APIStatusError as e:         # [Claude] anthropic.APIStatusError
        print(f'API 에러 ({e.status_code}) :{e.message}')
    except Exception as e:
        print(f'에러코드 :{e}')


# 현재파일에서 시작하면 처음으로 main() 함수를 바로 시작해 줌.
if __name__ == '__main__':
    main()
