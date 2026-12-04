# 경주에 대한 여행 포스터를 생성하시오
# 파일 이름은 직접입력 input으로 넣어서
# 사이즈도 직접입력
# [Claude] → [OpenAI] 로 바꾼 버전
# [Claude] 참고 이미지를 보고 SVG를 그림 → 크롬 캡처 (사실화 불가)
# [OpenAI] images.edit 에 참고 이미지를 직접 넣음 → 참고 이미지 기반으로 PNG 생성

import os
import time
from pathlib import Path
from dotenv import load_dotenv
import sys
from openai import OpenAI          # [Claude] from anthropic import Anthropic
import openai
#--------------------------------------------------------------
import base64
import binascii
from io import BytesIO
from PIL import Image,UnidentifiedImageError
# [Claude] from playwright.sync_api import sync_playwright → 삭제
#--------------------------------------------------------------------------------------------------------------------------
# 1. 파일 불러오기
load_dotenv()
api_key = os.getenv('open_api_key')
#--------------------------------------------------------------
# 파일위치 확인
LAB_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = LAB_DIR/'outputs'
#--------------------------------------------------------------------------------------------------------------------------
# 2. client 연결
client = OpenAI(api_key=api_key)
#-------------------------------------------------------------------------------------------------------------------------
# 3. 모델속성 설정
model = 'gpt-image-2'                       # [Claude] 'claude-haiku-5-5'
size_input = input('ex: 1536,1024>>').strip()

# 입력 한 번으로 튜플 만들기
size_parts = size_input.split(',')          # '1536,1024' → ['1536', '1024']
if len(size_parts) != 2 or not size_parts[0].strip().isdigit() or not size_parts[1].strip().isdigit():
    raise ValueError('크기는 1536,1024 형식으로 입력하세요')

EXPECTED_SIZE = (int(size_parts[0]), int(size_parts[1]))   # (1536, 1024)
image_size = f'{EXPECTED_SIZE[0]}x{EXPECTED_SIZE[1]}'       # [OpenAI] API에 넘길 '1536x1024'
image_quality = 'medium'
base_image_path = (OUTPUT_DIR/input('ex: gyeongju.png>>').strip()).with_suffix('.png')

# [Claude] 참고 이미지 url → base64 블록으로 Claude에게 보여줌
# [OpenAI] 참고 이미지 파일을 images.edit 에 그대로 넣음
reference_path = Path(input('참고 이미지 파일 경로>>').strip().strip('"')).expanduser()
if not reference_path.is_absolute():
    reference_path = LAB_DIR/reference_path
if not reference_path.is_file():
    raise FileNotFoundError(f'참고 이미지가 없습니다: {reference_path}')

poster_prompt = '''
첨부한 이미지를 참고해서 경주를 소개하는 사실적인 여행 포스터를 만든다.
위쪽에는 나중에 제목을 넣을 넓고 깨끗한 여백을 남긴다.
숫자, 워터마크, 사람 얼굴은 넣지 않는다.
'''.strip()
# [Claude] svg_instructions (SVG 코드만 출력, <text>/<image> 금지 등) → 필요 없음
#--------------------------------------------------------------------------------------------------------------------------
# [Claude] svg_to_png(svg_code, expected_size) : 크롬으로 SVG 캡처
# [OpenAI] decode_png : base64 → png 바이트
def decode_png(image_base64:str|None,expected_size:tuple[int,int])-> bytes:
    if not image_base64:
        raise ValueError('이미지가 없습니다.')
    try:
        image_bytes = base64.b64decode(image_base64,validate=True)
    except binascii.Error as e:
        raise ValueError(f'base64 변환 실패:{e}')
    # 이미지확인
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.load()
            if image.format != 'PNG':
                raise ValueError('반환된 이미지가 PNG 형식이 아닙니다.')
            if image.size != expected_size:
                raise ValueError(f'이미지 크기 다름:{image.size} (기대값 {expected_size})')
    except UnidentifiedImageError:
        raise ValueError('이미지를 인식할 수 없습니다.')
    return image_bytes
#--------------------------------------------------------------
# 이미지 생성모델 전달 / 저장위치 전달
def generate_poster() -> Path:
    started_at = time.perf_counter() # 시작시간

    # [Claude] client.messages.create(model, max_tokens=16000, output_config={'effort'}, system, messages)
    # [OpenAI] 참고 이미지가 있으면 images.edit / 없으면 images.generate
    with reference_path.open('rb') as reference_file:
        result = client.images.edit(
            model = model,
            image = reference_file,
            prompt = poster_prompt,
            size = image_size,
            quality = image_quality,
            output_format = 'png',
        )

    # [Claude] stop_reason 확인 + 글에서 <svg>~</svg> 잘라내기
    image_item = result.data[0] if result.data else None
    image_base64 = getattr(image_item,'b64_json',None)
    image_bytes = decode_png(image_base64,EXPECTED_SIZE)

    # 폴더에 이미지 저장
    OUTPUT_DIR.mkdir(parents=True,exist_ok=True)
    base_image_path.write_bytes(image_bytes)
    # [Claude] .svg 원본도 따로 저장 → OpenAI는 svg가 없음
    finished_at = time.perf_counter() - started_at

    usage = getattr(result,'usage',None)                  # [Claude] result.usage.output_tokens
    output_tokens = getattr(usage,'output_tokens',0) or 0
    print(f'생성파일:{base_image_path.resolve()}')
    print(f'이미지크기 :{image_size}')
    print(f'생성품질 :{image_quality}')
    print(f'소요시간 :{finished_at:.2f}초')
    print(f'소요토큰 :{output_tokens}')

    return base_image_path
#-----------------------------------------------------------
# 실행
def main() -> None:
    try:
        generate_poster() # 프로그램실행
    except Exception as e:
        print(f'에러코드:{e}')

if __name__ =='__main__':
    main()
