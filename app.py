import streamlit as st
import pandas as pd
from google import genai

# ==========================================
# 基本設定
# ==========================================
st.set_page_config(
    page_title="D論 文献管理ダッシュボード",
    page_icon="📚",
    layout="wide"
)

SHEET_ID = "1axpoBVKAD03J45Hff0DEIthCkzWgh9zkqLG2g2a3UDE"
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"
MODEL_NAME = "gemini-3-flash-preview"

# ==========================================
# パスワード認証（他人からのアクセス防止）
# ==========================================
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if not st.session_state.authenticated:
        st.title("🔒 論文管理システム ログイン")
        pwd = st.text_input("パスワードを入力してください", type="password")
        if st.button("ログイン"):
            if pwd == st.secrets["APP_PASSWORD"]:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("パスワードが違います")
        st.stop()

check_password()

# ==========================================
# スプレッドシートのデータ読み込み
# ==========================================
@st.cache_data(ttl=60)
def load_data():
    df = pd.read_csv(CSV_URL)
    df = df.fillna("")
    return df

try:
    df = load_data()
except Exception as e:
    st.error(f"スプレッドシートの読み込みに失敗しました。共有設定が「リンクを知っている全員」になっているか確認してください。\n詳細: {e}")
    st.stop()

# ==========================================
# サイドバー（検索・絞り込み・更新）
# ==========================================
st.sidebar.title("🔍 文献検索・フィルタ")

if st.sidebar.button("🔄 最新データに更新", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

keyword = st.sidebar.text_input("キーワード検索（タイトル・要約・手法など）")
author_filter = st.sidebar.text_input("著者名で絞り込み")
year_list = sorted([str(y) for y in df["出版年"].unique() if str(y) != ""], reverse=True)
selected_years = st.sidebar.multiselect("出版年で絞り込み", year_list)

# フィルタリング処理
filtered_df = df.copy()
if keyword:
    mask = filtered_df.apply(lambda row: keyword.lower() in str(row.values).lower(), axis=1)
    filtered_df = filtered_df[mask]
if author_filter:
    filtered_df = filtered_df[filtered_df["著者"].str.contains(author_filter, case=False, na=False)]
if selected_years:
    filtered_df = filtered_df[filtered_df["出版年"].astype(str).isin(selected_years)]

st.sidebar.markdown("---")
st.sidebar.metric("表示中の論文数", f"{len(filtered_df)} / {len(df)} 報")

# ==========================================
# メイン画面（3つのタブ切り替え）
# ==========================================
st.title("📚 博士論文 文献管理・分析システム")

tab1, tab2, tab3 = st.tabs([
    "📖 文献一覧・詳細閲覧",
    "🤖 全論文横断 AIレビューチャット",
    "📝 BibTeX 一括出力"
])

# --- タブ1：文献一覧・詳細閲覧 ---
with tab1:
    if len(filtered_df) == 0:
        st.info("条件に一致する論文がありません。")
    else:
        for idx, row in filtered_df.iterrows():
            header_text = f"【{row['出版年']}】 {row['タイトル']} （{row['著者']}）"
            with st.expander(header_text):
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**ジャーナル:** {row['ジャーナル']} | **タグ:** `{row['キーワードタグ']}`")
                with col2:
                    if row["PDFリンク"]:
                        st.link_button("📄 DriveでPDFを開く", row["PDFリンク"], use_container_width=True)

                st.info(f"**💡 3行要約:**\n{row['日本語要約（3行）']}")

                c1, c2 = st.columns(2)
                with c1:
                    st.markdown(f"**🎯 背景・目的**\n\n{row['背景・目的']}")
                    st.markdown(f"**🔬 手法**\n\n{row['手法']}")
                with c2:
                    st.markdown(f"**✨ 主な結果・新規性**\n\n{row['主な結果・新規性']}")
                    st.markdown(f"**⚠️ 限界・課題**\n\n{row['限界・課題']}")

                st.markdown("**📎 BibTeX（右上のアイコンでコピー）**")
                st.code(row["BibTeX"], language="bibtex")

# --- タブ2：全論文横断 AIレビューチャット ---
with tab2:
    st.subheader("🤖 蓄積された論文データをもとにAIと議論・レビュー作成")
    st.caption("現在サイドバーで絞り込まれている論文（全件または検索結果）の要約データをAIに読み込ませて質問できます。")

    user_question = st.text_area(
        "質問・指示を入力してください",
        placeholder="例：\n・これらの論文の主なアプローチを手法ごとに分類して比較表を作って\n・先行研究で共通して残されている課題（限界点）をまとめて、私の研究の新規性を主張するドラフトを書いて",
        height=120
    )

    if st.button("AIに質問する", type="primary"):
        if not user_question:
            st.warning("質問を入力してください。")
        elif len(filtered_df) == 0:
            st.warning("対象となる論文が0件です。")
        else:
            with st.spinner(f"{len(filtered_df)}報の論文データを横断分析中..."):
                # 論文データをテキスト化
                context_list = []
                for _, r in filtered_df.iterrows():
                    context_list.append(
                        f"■タイトル: {r['タイトル']} ({r['著者']}, {r['出版年']})\n"
                        f"要約: {r['日本語要約（3行）']}\n"
                        f"手法: {r['手法']}\n"
                        f"結果: {r['主な結果・新規性']}\n"
                        f"限界: {r['限界・課題']}\n"
                    )
                context_text = "\n---\n".join(context_list)

                prompt = f"""
あなたは博士論文の執筆を支援する専門の研究アシスタントです。
以下はデータベースに蓄積された学術論文の要約リストです。
この論文群の情報のみを根拠として、ユーザーの質問に論理的かつ学術的なトーンで回答してください。
言及する際は必ず（著者名, 出版年）の形式で出典を明記してください。

【論文データベース】
{context_text}

【ユーザーの質問】
{user_question}
"""
                try:
                    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
                    response = client.models.generate_content(
                        model=MODEL_NAME,
                        contents=prompt
                    )
                   st.markdown("### 回答結果")
                    st.markdown(response.text)
                except Exception as e:
                    st.error(f"AI生成中にエラーが発生しました: {e}")

# --- タブ3：BibTeX 一括出力 ---
with tab3:
    st.subheader("📝 参考文献リスト（BibTeX）一括出力")
    st.caption("現在絞り込まれている論文のBibTeXをまとめて出力します。LaTeXの .bib ファイルにそのまま貼り付けられます。")

    selected_titles = st.multiselect(
        "出力する論文を選択（初期状態は表示中の全論文）",
        options=filtered_df["タイトル"].tolist(),
        default=filtered_df["タイトル"].tolist()
    )

    bib_df = filtered_df[filtered_df["タイトル"].isin(selected_titles)]
    all_bibtex = "\n\n".join([str(b).strip() for b in bib_df["BibTeX"] if str(b).strip() != ""])

    st.code(all_bibtex, language="bibtex")
    st.download_button(
        label="📥 references.bib としてダウンロード",
        data=all_bibtex,
        file_name="references.bib",
        mime="text/plain"
    )
