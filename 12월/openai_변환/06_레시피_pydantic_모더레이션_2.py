# [과제] 요리재료 이미지를 입력하면 요리 추천 2개 이상
# [요리추천] / [요리제목], [요리재료], [요리시간], [요리순서]
# Pydantic, 모데레이션
# [Claude] → [OpenAI] 로 바꾼 버전
import os
import time
import sys
import base64
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv
import openai                      # [Claude] import anthropic
from openai import OpenAI          # [Claude] from anthropic import Anthropic
from pydantic import BaseModel, Field

# 1. 파일 불러오기
load_dotenv()
api_key = os.getenv('open_api_key')

# 2. client 생성
client = OpenAI(api_key=api_key)

# ----------------------------------------------------------------
# 설정
MODEL = 'gpt-5.6'                                    # [Claude] 'claude-haiku-5-5'
MODERATION_MODEL = 'omni-moderation-latest'          # [Claude] 모데레이션 모델 없음
LAB_DIR = Path(__file__).resolve().parent
allowed_effort = {'low','medium','high'}
allowed_details = {'auto','low','high','original'}   # [Claude] 검사용으로만 썼음 → [OpenAI] 실제로 전달
max_image_bytes = 10*1024*1024                       # [Claude] 5MB

# ----------------------------------------------------------------
# Pydantic 모델 - AI 응답 형식을 클래스로 정의 (Claude 버전과 같음)
class Recipe(BaseModel):                      # 요리 1개
    title: str = Field(description='요리제목')
    ingredients: list[str] = Field(description='요리재료 (사진에 없는 재료는 "추가 필요" 표시)')
    cook_time: str = Field(description='요리시간 (예: 약 15분)')
    steps: list[str] = Field(description='요리순서 (짧고 간단하게)')

class RecipeResult(BaseModel):                # 전체 응답
    # [OpenAI] 추가: 모데레이션 API는 '음식 사진인지'는 모름 → 여기서 같이 판단
    is_food_image: bool = Field(description='요리재료/음식 사진이면 true')
    found_ingredients: list[str] = Field(description='사진에서 확인된 재료')
    recipes: list[Recipe] = Field(description='추천 요리 2개 이상')

# [Claude] class ModerationResult(BaseModel) → 삭제 (OpenAI는 모데레이션 API가 있음)

# ----------------------------------------------------------------
# 인스트럭션 / 프롬프트
system_instructions = '''당신은 냉장고 재료 사진을 보고 요리를 추천하는 요리 전문가입니다.
사진에서 확인되는 재료를 중심으로, 집에서 쉽게 만들 수 있는 요리를 추천합니다.
사진에 없는 재료는 '추가 필요'라고 표시하고, 대체 재료가 있으면 함께 적습니다.
재료가 상했는지, 먹어도 안전한지는 사진만으로 판단하지 않습니다.
요리재료나 음식 사진이 아니면 is_food_image를 false로 하고 recipes는 비워 둡니다.'''

analysis_prompt = '''
사진 속 요리재료를 확인하고, 그 재료로 만들 수 있는 요리를 2개 이상 추천해 주세요.
요리마다 요리제목, 요리재료, 요리시간, 요리순서를 작성합니다.
확실하지 않은 재료는 '(추정)'을 붙여 주세요.
'''.strip()
# [Claude] moderation_instructions, moderation_prompt → 삭제

# ----------------------------------------------------------------
# 입력된 url 체크
def validate_web_url(image_url:str) -> str:
    cleaned_url = image_url.strip()
    if any(character.isspace() for character in cleaned_url):
        raise ValueError('URL에는 공백을 포함할 수 없습니다.')
    parsed = urlparse(cleaned_url)
    if parsed.scheme not in {'http','https'} or not parsed.netloc:
        raise ValueError('http,https로 시작하는 URL 주소를 입력하세요')
    return cleaned_url

# 로컬이미지 경로 체크
def resolve_local_path(raw_path:str) -> Path:
    cleaned_path = raw_path.strip().strip('"')
    candidate = Path(cleaned_path).expanduser()
    if not candidate.is_absolute():
        candidate = LAB_DIR / candidate
    return candidate.resolve()

# 이미지 파일 형식 체크 (매직 넘버)
def detect_image_mime(image_bytes:bytes) -> str:
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return 'image/jpeg'
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return 'image/png'
    if len(image_bytes) >= 12 and image_bytes.startswith(b'RIFF') and image_bytes[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('실제 형식이 jpg,png,webp가 아닙니다 제대로 된 이미지를 등록해주세요')

# 이미지 → data url
def to_data_url(image_path:Path) -> str:
    image_size = image_path.stat().st_size
    if image_size == 0:
        raise ValueError('빈 이미지 입니다.')
    if image_size > max_image_bytes:
        raise ValueError('최대 이미지 크기는 10MB입니다')
    image_byte = image_path.read_bytes()
    mime_type = detect_image_mime(image_byte)
    encoded = base64.b64encode(image_byte).decode('ascii')
    return f'data:{mime_type};base64,{encoded}'

# ----------------------------------------------------------------
# 모데레이션
# [Claude] 모데레이션 API가 없어서 messages.parse로 Claude에게 검사를 시킴 (요청 1번 + 토큰 사용)
# [OpenAI] moderations.create 전용 API (무료)
def moderate_image(image_source:str) -> None:
    result = client.moderations.create(
        model = MODERATION_MODEL,
        input = [{'type':'image_url','image_url':{'url':image_source}}],
    )
    moderation = result.results[0]
    if moderation.flagged:                     # [Claude] if not result.is_safe:
        # 걸린 항목 이름만 모으기 (예: violence, sexual)
        flagged_categories = [name for name, value in moderation.categories.model_dump().items() if value]
        raise ValueError(f'부적절한 이미지입니다: {flagged_categories}')

# ----------------------------------------------------------------
# 모델 전달 - 요리 추천
def analyze_image(image_source:str, effort:str, detail:str):
    started_at = time.perf_counter()

    # [Claude] image_source → {'type':'image','source':{...}} 블록으로 변환하는 코드 → 삭제

    # ① 모데레이션 먼저 (통과 못 하면 여기서 에러 → main의 except로)
    moderate_image(image_source)

    # ② 요리 추천 요청
    # [Claude] client.messages.parse(model, max_tokens, output_config, system, messages, output_format)
    response = client.responses.parse(
        model = MODEL,
        reasoning = {'effort':effort},
        instructions = system_instructions,
        input = [{
            'role':'user',
            'content':[
                {'type':'input_text','text':analysis_prompt},
                {'type':'input_image','image_url':image_source,'detail':detail},
            ],
        }],
        text_format = RecipeResult,              # [Claude] output_format = RecipeResult
        store = False,
    )

    elapsed = time.perf_counter() - started_at

    # [Claude] if response.stop_reason not in ('end_turn','stop_sequence'):
    if response.status != 'completed':
        raise RuntimeError(f'응답이 완료되지 않았습니다.:{response.status}')

    result = response.output_parsed              # [Claude] response.parsed_output
    if result is None:
        raise RuntimeError('응답결과 내용이 없습니다.')
    if not result.is_food_image:                 # [Claude] 모데레이션 단계에서 검사했음
        raise ValueError('요리재료 사진이 아닙니다.')
    if len(result.recipes) < 2:                  # 과제 조건: 2개 이상
        raise RuntimeError(f'추천 요리가 {len(result.recipes)}개뿐입니다. 다시 시도해 주세요.')

    # [Claude] response.usage.output_tokens (추론 포함)
    reasoning_tokens = response.usage.output_tokens_details.reasoning_tokens
    return result, elapsed, reasoning_tokens

# ----------------------------------------------------------------
# 출력 - Pydantic 객체에서 꺼내서 과제 형식으로 출력 (Claude 버전과 같음)
def print_result(result:RecipeResult) -> None:
    print('\n[확인된 재료]')
    print(', '.join(result.found_ingredients))

    print('\n[요리추천]')
    for number, recipe in enumerate(result.recipes, start=1):
        print(f'\n{number}.')
        print(f'[요리제목] {recipe.title}')
        print(f'[요리재료] {", ".join(recipe.ingredients)}')
        print(f'[요리시간] {recipe.cook_time}')
        print('[요리순서]')
        for step_number, step in enumerate(recipe.steps, start=1):
            print(f'  {step_number}. {step}')

# ----------------------------------------------------------------
# 프로그램 시작
def main() -> None:
    try:
        mode = input('입력방식을 선택하세요.(url/file):').strip().lower()
        effort = input('추론수준을 선택하세요.(low/medium/high, 기본 medium):').strip().lower()
        detail = input('세부수준을 선택하세요.(auto/low/high/original, 기본 high):').strip().lower()
        effort = effort or 'medium'
        detail = detail or 'high'

        if effort not in allowed_effort:
            raise ValueError(f'추론수준은 {allowed_effort} 중 하나여야 합니다')
        if detail not in allowed_details:
            raise ValueError(f'세부수준은 {allowed_details} 중 하나여야 합니다')

        if mode == 'url':
            image_source = validate_web_url(input('이미지 url 입력:'))
        elif mode == 'file':
            image_path = resolve_local_path(input('로컬 이미지 경로 입력:'))
            image_source = to_data_url(image_path)
        else:
            raise ValueError('입력방식은 url 또는 file 만 가능합니다')

        result, elapsed, reasoning_tokens = analyze_image(
            image_source=image_source,
            effort=effort,
            detail=detail,
        )

        print_result(result)
        print('\n[추론수준]', effort)
        print('[이미지 세부수준]', detail)
        print(f'[소요시간] {elapsed:.2f}초')
        print('[추론토큰]', reasoning_tokens)

    except openai.APIStatusError as e:           # [Claude] anthropic.APIStatusError
        print(f'API 에러 ({e.status_code}) :{e.message}')
    except Exception as e:
        print(f'에러코드 :{e}')


if __name__ == '__main__':
    main()
