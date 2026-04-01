import os
import google.generativeai as genai
from dotenv import load_dotenv
from PIL import Image
from pathlib import Path

# 환경 설정 및 폴더 생성
load_dotenv()
os.makedirs("receipts", exist_ok=True)
os.makedirs("receipts/error", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

# API 키 설정
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("Error: .env 파일에 GEMINI_API_KEY가 설정되어 있지 않습니다.")
    exit()

genai.configure(api_key=api_key)

def read_first_receipt():
    # receipts 폴더에서 첫 번째 이미지 파일 찾기
    receipts_path = Path("receipts")
    image_extensions = (".png", ".jpg", ".jpeg")
    image_files = [f for f in receipts_path.iterdir() if f.suffix.lower() in image_extensions]

    if not image_files:
        print("Error: 'receipts' 폴더에 이미지 파일(.png, .jpg, .jpeg)이 없습니다.")
        return

    first_image_path = image_files[0]
    print(f"[*] 분석할 파일: {first_image_path.name}")

    # Gemini 모델 설정
    model = genai.GenerativeModel("gemini-2.5-flash")

    # 프롬프트 구성
    prompt = """
    영수증 이미지에서 다음 정보를 추출하고, 상호명과 구매 내역을 바탕으로 카테고리를 분류하세요:
    1. 날짜 (YYYY-MM-DD 형식)
    2. 상호명
    3. 공급가액 (기호와 쉼표를 제외한 순수 숫자만)
    4. 부가세 (기호와 쉼표를 제외한 순수 숫자만)
    5. 카테고리 (식비, 교통비, 사무용품, 숙박비, 기타 중 하나 선택)
    
    만약 비어있거나 찾을 수 없는 항목은 '없음'으로 표시하세요.
    결과는 코드 블록 없이 다음 형식으로만 출력하세요:
    날짜: [내용]
    상호명: [내용]
    공급가액: [내용]
    부가세: [내용]
    카테고리: [내용]
    """

    try:
        # 이미지 열기 및 분석
        img = Image.open(first_image_path)
        response = model.generate_content([prompt, img])
        result_text = response.text.strip()

        # 결과 파싱 및 표 형식 출력
        lines = result_text.split("\n")
        data = {}
        for line in lines:
            if ":" in line:
                key, val = line.split(":", 1)
                data[key.strip()] = val.strip()

        # ASCII 아트 표 생성
        print("\n" + "="*55)
        print("|{:^53}|".format("영수증 분석 결과 (Test)"))
        print("="*55)
        print("| {:<15} | {:<33} |".format("항목", "내용"))
        print("-" * 55)
        for key in ["날짜", "상호명", "카테고리", "공급가액", "부가세"]:
            print("| {:<15} | {:<33} |".format(key, data.get(key, "없음")))
        
        # 계산된 필드 출력
        supply = int(data.get("공급가액", "0").replace(",", "")) if data.get("공급가액", "0").isdigit() else 0
        vat = int(data.get("부가세", "0").replace(",", "")) if data.get("부가세", "0").isdigit() else 0
        print("| {:<15} | {:<33} |".format("합계금액", f"{supply + vat:,}"))
        print("="*55)

    except Exception as e:
        print(f"Error during analysis: {e}")

if __name__ == "__main__":
    read_first_receipt()
