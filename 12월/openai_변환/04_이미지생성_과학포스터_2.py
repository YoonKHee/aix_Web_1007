# 이미지 생성 - 중학교 봄 과학 축제 포스터
# [Claude] → [OpenAI] 로 바꾼 버전
# [Claude] 이미지 생성 모델이 없어서 SVG 코드를 글로 받고 → playwright로 PNG 캡처
# [OpenAI] gpt-image-2가 PNG를 직접 만들어 줌 → playwright, svg 필요 없음
import os
import time
from pathlib import Path
from dotenv import load_dotenv
import sys
from openai import OpenAI          # [Claude] from anthropic import Anthropic
import openai

# 이미지 생성관련-------------------------------------------------------------------------------------------------
import base64
import binascii # 아스키 코드로 바꾸는것
from io import BytesIO # 메모리에서 이미지를 체크할 수 있는 라이브러리
from PIL import Image,UnidentifiedImageError # 이미지 열기. 크기 체크 / 인식오류
# [Claude] from playwright.sync_api import sync_playwright → 삭제

# 1. 파일불러오기
load_dotenv()
api_key = os.getenv('open_api_key')
#---------------------------------------------------------------------------------------------------------------
# 파일저장 위치확인
LAB_DIR =  Path(__file__).resolve().parent
OUTPUT_DIR = Path(__file__).resolve().parent/'outputs'
#---------------------------------------------------------------------------------------------------------------
# 2. client 연결
client = OpenAI(api_key=api_key)
#---------------------------------------------------------------------------------------------------------------
# 3. 모델 속성값 설정
model = 'gpt-image-2'                 # [Claude] 'claude-haiku-5-5' (글 모델로 SVG 작성)
image_size = '1536x1024'              # x (곱하기 기호 * 아님)  [Claude] 인스트럭션에 크기를 적음
EXPECTED_SIZE = (1536,1024)           # 생성된 이미지 사이즈 확인
image_quality = 'medium'              # low/medium/high  [Claude] effort로 대신했음
base_image_path = OUTPUT_DIR/'image_science.png'   # [Claude] .svg + .png 두 개 저장

poster_prompt ='''
중학교 봄 과학 축제 포스터에 사용할 글자가 없는 가로형 배경 일러스트.
밝은 아이보리 배경, 파란 격자무늬 모서리, 망원경, 행성 모형,
현미경, 새싹이 자라는 친환경 실험 장치가 조화롭게 배치되어 있다.
깔끔한 평면 벡터와 부드러운 3차원 질감을 결합하고,
위쪽에는 나중에 제목을 넣을 넓고 깨끗한 여백을 남긴다.
오른쪽 아래에는 나중에 새 요소를 추가할 수 있도록 단순한 빈 공간을 남긴다.
글자, 숫자, 학교 로고, 워터마크, 사람 얼굴은 넣지 않는다.
'''.strip()
# [Claude] svg_instructions (SVG 코드만 출력하라는 지시) → 필요 없음
#---------------------------------------------------------------------------------------------------------------
# Openai 에서 이미지 전달 파일은 base64 코드로 넘어옴 → 실제 png 바이트로 변환
# [Claude] svg_to_png() : 크롬으로 SVG를 열어서 캡처
def decode_png(image_base64:str|None,expected_size:tuple[int,int])-> bytes:
    if not image_base64:
        raise ValueError('이미지가 없습니다.')
    # 이미지 변환
    try:
        image_bytes = base64.b64decode(image_base64,validate=True)
    except binascii.Error as e:
        raise ValueError(f'base64 변환 실패:{e}')     # print → raise (아래로 진행 안 되게)
    # 이미지 확인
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
#---------------------------------------------------------------------------------------------------------------
# 이미지를 생성해달라고 모델 전달 / 이미지를 저장한 위치 전달
def generate_poster() -> Path:
    started_at = time.perf_counter() # 시작시간
    # [Claude] client.messages.create(model, max_tokens=16000, system=svg_instructions, messages=[...])
    result = client.images.generate(
        model = model,
        prompt = poster_prompt,
        size = image_size,
        quality = image_quality,
        output_format = 'png',
    )

    image_item = result.data[0] if result.data else None
    # [Claude] text에서 <svg ... </svg> 부분을 잘라냄
    image_base64 = getattr(image_item,'b64_json',None)
    image_bytes = decode_png(image_base64,EXPECTED_SIZE)

    # 파일저장
    OUTPUT_DIR.mkdir(parents=True,exist_ok=True)
    base_image_path.write_bytes(image_bytes)
    finished_at = time.perf_counter() - started_at

    # 소요토큰
    # [Claude] result.usage.output_tokens
    usage = getattr(result,'usage',None)
    output_tokens = getattr(usage,'output_tokens',0) or 0

    print(f'생성파일:{base_image_path.resolve()}')
    print(f'이미지크기 :{image_size}')
    print(f'생성품질 :{image_quality}')
    print(f'소요시간 :{finished_at:.2f}초')
    print(f'소요토큰 :{output_tokens}')
    return base_image_path
#---------------------------------------------------------------------------------------------------------------
# 실행
def main() -> None:
    try:
        generate_poster() # 프로그램실행
    except Exception as e:
        print(f'에러코드:{e}')

if __name__ =='__main__':
    main()
