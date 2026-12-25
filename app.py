import streamlit as st
import re
import json
import os
import random
import time

st.set_page_config(page_title="Тест", page_icon="📝", layout="centered")

QUESTIONS_FILE = "Тестовые вопросы для самопроверки 126 вопросов.txt"
ANSWERS_FILE = "answers.json"
NUM_QUESTIONS = 50
TEST_DURATION_MINUTES = 60
LETTERS = "ABCDEFGHIJ"
CYR_TO_LAT = str.maketrans("АВСЕ", "ABCE")


# ---------- Парсер исходного .txt ----------
def parse_questions(path: str):
    with open(path, "r", encoding="utf-8-sig") as f:
        content = f.read()

    pattern = re.compile(
        r"^Вопрос\s+(\d+)\.\s*(.*?)(?=^Вопрос\s+\d+\.|\Z)",
        re.MULTILINE | re.DOTALL,
    )

    questions = []
    for m in pattern.finditer(content):
        num = int(m.group(1))
        block = m.group(2).strip()
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]

        q_lines, options = [], []
        for line in lines:
            if line.startswith("○"):
                options.append(line.lstrip("○").strip())
            elif options:
                options[-1] += " " + line
            else:
                q_lines.append(line)

        questions.append({
            "num": num,
            "question": " ".join(q_lines).strip(),
            "options": options,
        })
    return questions


@st.cache_data
def load_questions():
    return parse_questions(QUESTIONS_FILE)


def ensure_answers_file():
    if not os.path.exists(ANSWERS_FILE):
        with open(QUESTIONS_FILE, "r", encoding="utf-8-sig") as f:
            nums = [int(x) for x in re.findall(r"^Вопрос\s+(\d+)\.", f.read(), re.MULTILINE)]
        template = {str(n): "" for n in sorted(nums)}
        with open(ANSWERS_FILE, "w", encoding="utf-8") as f:
            json.dump(template, f, ensure_ascii=False, indent=2)
        return None
    try:
        with open(ANSWERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        st.error(
            f"Ошибка в файле `{ANSWERS_FILE}`: {e}\n\n"
            "Проверьте, что все ключи в двойных кавычках, между парами стоят запятые, "
            "а в конце последней пары запятой нет."
        )
        st.stop()


def normalize_letter(v: str) -> str:
    return str(v).translate(CYR_TO_LAT).strip().upper()


# ---------- Загрузка ----------
questions = load_questions()
raw_answers = ensure_answers_file()

st.title("📝 Тест")

if raw_answers is None:
    st.warning(
        f"Создан шаблон `{ANSWERS_FILE}` ({len(questions)} записей). "
        "Впишите правильные ответы буквами (A / B / C / D / …) и обновите страницу."
    )
    st.code('{\n  "1": "A",\n  "2": "B",\n  "3": "C"\n}', language="json")
    st.stop()

missing = [k for k, v in raw_answers.items() if not str(v).strip()]
if missing:
    st.warning(f"В `{ANSWERS_FILE}` не заполнено ответов: **{len(missing)}**")
    with st.expander("Показать незаполненные номера"):
        st.write(", ".join(sorted(missing, key=int)))
    st.stop()

answers_key = {}
for k, v in raw_answers.items():
    letter = normalize_letter(v)
    if letter and letter[0] in LETTERS:
        answers_key[int(k)] = LETTERS.index(letter[0])

valid_questions = [
    q for q in questions
    if q["num"] in answers_key and 0 <= answers_key[q["num"]] < len(q["options"])
]
if not valid_questions:
    st.error("Ни одного вопроса с корректным ответом не найдено.")
    st.stop()


# ---------- Таймер ----------
def get_remaining():
    if "start_time" not in st.session_state:
        return None
    elapsed = time.time() - st.session_state.start_time
    return max(0, TEST_DURATION_MINUTES * 60 - elapsed)


def format_time(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


@st.fragment(run_every=1)
def timer_fragment():
    if st.session_state.get("finished"):
        return
    remaining = get_remaining()
    if remaining is None:
        return
    if remaining <= 0:
        st.session_state.finished = True
        st.session_state.time_expired = True
        st.rerun(scope="app")
    if remaining <= 300:
        st.error(f"⏱ Осталось времени: **{format_time(remaining)}**")
    elif remaining <= 600:
        st.warning(f"⏱ Осталось времени: **{format_time(remaining)}**")
    else:
        st.info(f"⏱ Осталось времени: **{format_time(remaining)}**")


# ---------- Управление состоянием ----------
def start_test():
    n = min(NUM_QUESTIONS, len(valid_questions))
    sampled = random.sample(valid_questions, n)

    prepared = []
    for q in sampled:
        opts = list(q["options"])
        right_text = opts[answers_key[q["num"]]]
        random.shuffle(opts)
        new_right = opts.index(right_text)
        prepared.append({
            "num": q["num"],
            "question": q["question"],
            "options": opts,
            "correct": new_right,
        })

    st.session_state.test_questions = prepared
    st.session_state.user_answers = {}
    st.session_state.current = 0
    st.session_state.finished = False
    st.session_state.started = True
    st.session_state.start_time = time.time()
    st.session_state.time_expired = False


def reset():
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def save_choice(idx):
    st.session_state.user_answers[idx] = st.session_state.get(f"radio_{idx}")


# ---------- Стартовый экран ----------
if not st.session_state.get("started"):
    st.write(f"Всего вопросов в базе: **{len(valid_questions)}**")
    st.write(f"Будет выдано случайно: **{min(NUM_QUESTIONS, len(valid_questions))}** (без повторов)")
    st.write(f"Время на прохождение: **{TEST_DURATION_MINUTES} минут**")
    if st.button("Начать тест", type="primary", use_container_width=True):
        start_test()
        st.rerun()
    st.stop()


# ---------- Страховочная проверка истечения времени ----------
if not st.session_state.get("finished"):
    remaining = get_remaining()
    if remaining is not None and remaining <= 0:
        st.session_state.finished = True
        st.session_state.time_expired = True
        st.rerun()


qs = st.session_state.test_questions
total = len(qs)


# ---------- Экран результатов ----------
if st.session_state.finished:
    st.header("Результаты")

    if st.session_state.get("time_expired"):
        st.warning("⏰ Время вышло! Тест завершён автоматически.")

    correct = 0
    wrong = []
    for i, q in enumerate(qs):
        user = st.session_state.user_answers.get(i)
        right = q["correct"]
        if user == right:
            correct += 1
        else:
            wrong.append((i, q, user, right))

    pct = correct / total * 100 if total else 0
    st.metric("Баллы", f"{correct} / {total}", f"{pct:.1f}%")
    st.progress(correct / total if total else 0)

    if not wrong:
        st.success("🎉 Ошибок нет — все ответы верные!")
    else:
        st.subheader(f"Разбор ошибок ({len(wrong)})")
        for i, q, user, right in wrong:
            title = q["question"][:70].replace("\n", " ")
            if len(q["question"]) > 70:
                title += "…"
            with st.expander(f"❌ Вопрос {i + 1}: {title}"):
                st.markdown(f"**Вопрос:** {q['question']}")
                for j, opt in enumerate(q["options"]):
                    L = LETTERS[j]
                    if j == right:
                        st.markdown(f"✅ **{L}.** {opt}")
                    elif j == user:
                        st.markdown(f"❌ **{L}.** {opt}")
                    else:
                        st.markdown(f"&nbsp;&nbsp;&nbsp;{L}. {opt}")
                user_str = (
                    f"{LETTERS[user]}. {q['options'][user]}"
                    if user is not None else "— (не отвечено)"
                )
                right_str = f"{LETTERS[right]}. {q['options'][right]}"
                st.markdown(f"**Ваш ответ:** {user_str}")
                st.markdown(f"**Правильный ответ:** {right_str}")

    if st.button("Пройти ещё раз", type="primary", use_container_width=True):
        reset()
        st.rerun()
    st.stop()


# ---------- Экран вопроса ----------
timer_fragment()

i = st.session_state.current
q = qs[i]
opts = q["options"]

with st.sidebar:
    st.write("**Навигация**")
    for j in range(total):
        if j == i:
            mark = "🔵"
        elif j in st.session_state.user_answers:
            mark = "🟢"
        else:
            mark = "⚪"
        if st.button(f"{mark} Вопрос {j + 1}", key=f"nav_{j}", use_container_width=True):
            st.session_state.current = j
            st.rerun()

st.write(f"### Вопрос {i + 1} из {total}")
st.progress(i / total)
st.markdown(f"**{q['question']}**")

current = st.session_state.user_answers.get(i)
default = current if current is not None and 0 <= current < len(opts) else None

st.radio(
    "Выберите ответ:",
    range(len(opts)),
    index=default,
    format_func=lambda x: f"{LETTERS[x]}. {opts[x]}",
    key=f"radio_{i}",
    on_change=save_choice,
    args=(i,),
)

c1, c2, c3 = st.columns(3)
with c1:
    if i > 0 and st.button("← Назад", use_container_width=True):
        st.session_state.current -= 1
        st.rerun()
with c3:
    if i < total - 1:
        if st.button("Далее →", type="primary", use_container_width=True):
            st.session_state.current += 1
            st.rerun()
    else:
        if st.button("Завершить", type="primary", use_container_width=True):
            st.session_state.finished = True
            st.rerun()

st.caption(f"Отвечено: {len(st.session_state.user_answers)} / {total}")
