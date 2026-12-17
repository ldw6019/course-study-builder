#!/usr/bin/env python3
"""스킬 회귀 시험: 실제로 지적된 실패 사례로 검사기, 문제집 HTML, 원본 없이 읽기 도구를 확인한다.

  python tests/run.py                  # 저장소의 course-study-builder.skill을 풀어서 시험
  python tests/run.py <skill 폴더>      # 풀어 둔 스킬 폴더를 시험 (고치는 중일 때)

cases/slides_in_order.md  09장 화면에서 이해가 안 된다고 지적된 섹션을 슬라이드 순서 그대로 옮긴 것 (나쁜 예)
cases/concept_first.md    같은 내용을 개념 단위로 다시 쓴 것 (좋은 예, reference/content.md §0의 After)
새 실패 사례를 받으면 cases/에 더하고 여기에 기대하는 검사 결과를 적는다. 브라우저도 PDF도 쓰지 않는다.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
FAILS = []


def check(cond, msg):
    print(("  ok    " if cond else "  FAIL  ") + msg)
    if not cond:
        FAILS.append(msg)


def run(skill, script, *args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(skill / "scripts" / script)] + [str(a) for a in args],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    return r.returncode, r.stdout + r.stderr


def unit(tmp, name, src):
    d = tmp / name / "_study"
    d.mkdir(parents=True)
    shutil.copy(src, d / "STUDY.md")
    (d / "verify.md").write_text("# 검증\n", encoding="utf-8")
    return d / "STUDY.md"


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="csb-test-"))
    try:
        if len(sys.argv) > 1:
            skill = pathlib.Path(sys.argv[1]).resolve()
        else:
            with zipfile.ZipFile(REPO / "course-study-builder.skill") as z:
                z.extractall(tmp / "skill")
            skill = tmp / "skill" / "course-study-builder"
        print("스킬:", skill)

        print("\n[1] 나쁜 예: 슬라이드 순서 그대로 (09장 페이지 테이블 사례)")
        bad = unit(tmp, "bad", HERE / "cases" / "slides_in_order.md")
        code, out = run(skill, "check_study.py", bad)
        check(code == 0, "형식 오류는 없다 (내용 문제는 경고로 잡는다)")
        check("slide title" in out or "slide" in out.lower(), "'사례와 핵심 Q&A', '정리 Q&A' 제목을 경고한다")
        check("arithmetic" in out, "산수만 담은 out 블록을 경고한다")
        check("points at the source" in out, "'탐구 9-1'처럼 원본을 가리키는 말을 경고한다")
        check("no question for this concept" in out, "문제가 없는 개념 섹션을 경고한다")
        check("review rows" in out, "복습 질문이 너무 적다고 경고한다")

        print("\n[2] 좋은 예: 개념 단위, 제목에 쪽 범위 없음")
        good = unit(tmp, "good", HERE / "cases" / "concept_first.md")
        code, out = run(skill, "check_study.py", good)
        check(code == 0, "제목에 쪽 범위가 없어도 오류가 아니다")
        for w in ("slide title", "arithmetic", "points at the source", "no question for this concept",
                  "page number inside a sentence", "pages not mentioned"):
            check(w not in out, "경고 없음: %s" % w)

        print("\n[3] 문제집 HTML")
        html = tmp / "good.html"
        code, out = run(skill, "workbook.py", good, "-o", html)
        check(code == 0, "만들어진다")
        doc = html.read_text(encoding="utf-8") if html.exists() else ""
        check(doc.count('class="q"') == 3, "복습 질문 3개가 모두 들어간다")
        secs = re.findall(r'<section class="concept" id="(c\d+)">(.*?)</section>', doc, re.S)
        check([s.count('class="q"') for _, s in secs] == [1, 1, 1], "질문이 쪽 표시에 맞는 개념 아래로 하나씩 간다")
        visible = re.sub(r"<script>.*?</script>|<style>.*?</style>", "", doc, flags=re.S)
        check(not re.search(r"\(p\.\s?\d", visible), "쪽 표시 (p.N)가 화면에 찍히지 않는다")
        check("<details class=\"ans\">" in doc and "<details class=\"ans\" open" not in doc, "답은 접힌 채로 시작한다")
        check("localStorage" in doc, "채점 기록을 브라우저에 남긴다")
        ex = tmp / "ex"
        (ex / "_study").mkdir(parents=True)
        shutil.copy(skill / "assets" / "STUDY.example.md", ex / "_study" / "STUDY.md")
        code, out = run(skill, "workbook.py", ex / "_study" / "STUDY.md", "-o", tmp / "ex.html")
        exdoc = (tmp / "ex.html").read_text(encoding="utf-8") if (tmp / "ex.html").exists() else ""
        check(code == 0 and all(k in exdoc for k in ("객관식", "OX", "빈칸", "생각 카드", "토론형")),
              "예제 단원: 카드와 문제은행(객관식, OX, 빈칸)이 모두 들어간다")

        print("\n[4] 원본 없이 읽기용 글")
        code, out = run(skill, "coldread.py", good)
        cold = (good.parent / "coldread.md").read_text(encoding="utf-8") if code == 0 else ""
        check(code == 0, "만들어진다")
        check("(p." not in cold, "쪽 표시가 빠진다")
        check("## 질문" in cold and "20480번지다" not in cold.split("## 질문")[-1], "질문만 있고 답은 없다")
        check("malloc이 돌려주는 주소는 논리 주소다" in cold, "본문 제목과 내용이 들어간다")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n결과:", "모두 통과" if not FAILS else "%d개 실패" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
