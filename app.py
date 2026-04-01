import streamlit as st
import os
import re
import pandas as pd
import google.generativeai as genai
from io import BytesIO
from PIL import Image
from dotenv import load_dotenv

# 환경 및 API 설정
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if api_key:
    genai.configure(api_key=api_key)

st.set_page_config(page_title="영수증 자동 처리기", page_icon="🧾", layout="wide")

# 스타일 설정
st.markdown("""
<style>
    .main {
        background-color: #f8f9fa;
    }
    .stButton>button {
        width: 100%;
        border-radius: 10px;
        height: 3em;
        background-color: #4CAF50;
        color: white;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

def clean_amount(text):
    if not text or text == "없음":
        return 0
    return int(re.sub(r'[^\d]', '', str(text)))

def analyze_receipt(image_bytes):
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        img = Image.open(BytesIO(image_bytes))
        
        prompt = """
        이미지에서 날짜(YYYY-MM-DD), 상호명, 공급가액, 부가세를 추출하고, 상호명과 구매 내역을 바탕으로 카테고리를 분류하세요.
        금액은 숫자만 추출하고, 없으면 '없음'으로 표시하세요.
        카테고리는 반드시 다음 중 하나로 분류하세요: 식비, 교통비, 사무용품, 숙박비, 기타.
        
        날짜: [내용]
        상호명: [내용]
        공급가액: [내용]
        부가세: [내용]
        카테고리: [내용]
        """
        
        response = model.generate_content([prompt, img])
        lines = response.text.strip().split("\n")
        
        data = {}
        for line in lines:
            if ":" in line:
                k, v = line.split(":", 1)
                key = k.strip()
                val = v.strip()
                if "가액" in key or "부가세" in key:
                    data[key] = clean_amount(val)
                else:
                    data[key] = val
        
        # 계산된 필드 추가
        data["합계금액"] = data.get("공급가액", 0) + data.get("부가세", 0)
        data["부가세포함"] = "포함" if data.get("부가세", 0) > 0 else "미포함"
        
        return data
    except Exception as e:
        return {"error": str(e)}

def main():
    st.title("🧾 영수증 자동 처리기")
    st.info("영수증 이미지를 업로드하면 Gemini AI가 내용을 분석하여 엑셀로 정리해 드립니다.")
    
    # 사이드바 설정
    st.sidebar.header("설정")
    api_key_input = st.sidebar.text_input("Gemini API Key", value=api_key or "", type="password")
    
    if api_key_input:
        genai.configure(api_key=api_key_input)

    # 메인 업로드 섹션
    uploaded_files = st.file_uploader("영수증 이미지를 선택하세요", type=["png", "jpg", "jpeg"], accept_multiple_files=True)

    if uploaded_files:
        if st.button("영수증 분석 시작"):
            all_results = []
            progress_bar = st.progress(0)
            
            for i, uploaded_file in enumerate(uploaded_files):
                st.write(f"[*] {uploaded_file.name} 분석 중...")
                img_bytes = uploaded_file.read()
                result = analyze_receipt(img_bytes)
                
                if "error" not in result:
                    result["파일명"] = uploaded_file.name
                    all_results.append(result)
                else:
                    st.error(f"[-] {uploaded_file.name} 분석 실패: {result['error']}")
                
                progress_bar.progress((i + 1) / len(uploaded_files))

            if all_results:
                df = pd.DataFrame(all_results)
                
                # 결과 요약 표시
                success_count = len(all_results)
                failure_count = len(uploaded_files) - success_count
                
                # 데이터 프레임 출력 (스타일 적용: '미포함' 또는 0인 항목 빨간색 표시)
                st.subheader("추출 데이터 요약")
                
                # 컬럼 순서 재조정
                columns_order = ["파일명", "날짜", "상호명", "카테고리", "공급가액", "부가세", "부가세포함", "합계금액"]
                df = df[columns_order]
                
                def highlight_failures(val):
                    color = 'red' if val == "없음" or val == 0 or val == "미포함" else None
                    return f'color: {color}' if color else ''

                styled_df = df.style.map(highlight_failures)
                st.dataframe(styled_df, use_container_width=True)

                # 요약 통계 표시
                total_sum = df["합계금액"].sum()
                st.markdown(f"### 📊 처리 요약")
                st.markdown(f"**✅ 성공 {success_count}건 | ❌ 실패 {failure_count}건**")
                st.markdown(f"**💰 전체 합계금액: {total_sum:,}원**")

                # 엑셀 다운로드 (맨 아래 합계 행 추가)
                excel_df = df.copy()
                total_row = pd.Series(["전체 합계", "", "", "", excel_df["공급가액"].sum(), excel_df["부가세"].sum(), "", excel_df["합계금액"].sum()], index=columns_order)
                excel_df = pd.concat([excel_df, total_row.to_frame().T], ignore_index=True)
                
                output = BytesIO()
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    excel_df.to_excel(writer, index=False)
                
                st.download_button(
                    label="📂 분석 결과 엑셀로 다운로드 (합계 포함)",
                    data=output.getvalue(),
                    file_name="receipt_analysis_with_totals.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

if __name__ == "__main__":
    main()
