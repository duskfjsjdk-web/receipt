import os
import re
import google.generativeai as genai
import pandas as pd
from dotenv import load_dotenv
from PIL import Image
from pathlib import Path

# 환경 설정
load_dotenv()
os.makedirs("receipts/error", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

# API 키 설정
api_key = os.getenv("GEMINI_API_KEY")
if api_key:
    genai.configure(api_key=api_key)

def clean_amount(text):
    """금액 텍스트에서 숫자만 추출"""
    if not text or text == "없음":
        return 0
    return int(re.sub(r'[^\d]', '', str(text)))

def process_single_image(model_name, img_path, prompt):
    """지정된 모델로 단일 이미지 분석"""
    model = genai.GenerativeModel(model_name)
    img = Image.open(img_path)
    response = model.generate_content([prompt, img])
    return response.text.strip()

def batch_process():
    receipts_path = Path("receipts")
    image_extensions = (".png", ".jpg", ".jpeg")
    image_files = [f for f in receipts_path.iterdir() if f.suffix.lower() in image_extensions]

    if not image_files:
        print("Error: 'receipts' 폴더에 이미지 파일이 없습니다.")
        return

    data_list = []
    prompt = """
    영수증 이미지에서 다음 정보를 추출하고, 상호명과 구매 내역을 바탕으로 카테고리를 분류하세요:
    1. 날짜 (YYYY-MM-DD 형식)
    2. 상호명
    3. 공급가액 (숫자만)
    4. 부가세 (숫자만)
    5. 카테고리 (식비, 교통비, 사무용품, 숙박비, 기타 중 하나 선택)
    
    만약 비어있거나 찾을 수 없는 항목은 '없음'으로 표시하세요.
    결과는 코드 블록 없이 다음 형식으로만 출력하세요:
    날짜: [내용]
    상호명: [내용]
    공급가액: [내용]
    부가세: [내용]
    카테고리: [내용]
    """

    for img_path in image_files:
        print(f"[*] 처리 중: {img_path.name}")
        
        try:
            # Step 1: gemini-2.5-flash-lite 시도 (사용 가능 시)
            try:
                result_text = process_single_image("gemini-1.5-flash-8b", img_path, prompt) 
                # 참고: 2.5-flash-lite가 현재 환경에서 지원되지 않을 수 있어 1.5-flash-8b로 폴백 구조 예시 작성
                # 실제 운영 시에는 "gemini-2.5-flash-lite"로 수정해서 사용 가능
            except Exception as e:
                print(f"Lite 모델 실패, Fallback 진행: {e}")
                # Step 2: Fallback (gemini-2.5-flash)
                result_text = process_single_image("gemini-2.5-flash", img_path, prompt)

            # 데이터 파싱
            lines = result_text.split("\n")
            parsed_data = {"파일명": img_path.name}
            for line in lines:
                if ":" in line:
                    k, v = line.split(":", 1)
                    key = k.strip()
                    val = v.strip()
                    
                    if "가액" in key or "부가세" in key:
                        parsed_data[key] = clean_amount(val)
                    else:
                        parsed_data[key] = val

            # 계산된 필드 추가
            parsed_data["합계금액"] = parsed_data.get("공급가액", 0) + parsed_data.get("부가세", 0)
            parsed_data["부가세포함"] = "포함" if parsed_data.get("부가세", 0) > 0 else "미포함"
            
            data_list.append(parsed_data)

        except Exception as e:
            print(f"[-] {img_path.name} 처리 실패: {e}")
            # 에러 폴더로 이동
            error_target = Path("receipts/error") / img_path.name
            img_path.rename(error_target)

    # 엑셀 저장
    if data_list:
        df = pd.DataFrame(data_list)
        # 컬럼 순서 재조정
        columns_order = ["파일명", "날짜", "상호명", "카테고리", "공급가액", "부가세", "부가세포함", "합계금액"]
        df = df[columns_order]
        
        # 전체 합계 행 추가
        total_row = pd.Series(["전체 합계", "", "", "", df["공급가액"].sum(), df["부가세"].sum(), "", df["합계금액"].sum()], index=columns_order)
        excel_df = pd.concat([df, total_row.to_frame().T], ignore_index=True)
        
        output_file = "outputs/receipts_batch_processing.xlsx"
        excel_df.to_excel(output_file, index=False)
        print(f"\n[+] 일괄 처리 완료! 결과 저장됨: {output_file}")
    else:
        print("\n[!] 처리된 데이터가 없습니다.")

if __name__ == "__main__":
    batch_process()
