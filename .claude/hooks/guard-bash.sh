#!/usr/bin/env bash
# PreToolUse(Bash): 위험한 명령을 막거나 확인을 받는다. settings.json 의 deny 는 앞부분 일치라
# 'git push origin main --force', 'rm -fr x' 같은 변형을 못 잡아서 명령 전체를 검사한다.
#   강제 push(--force, -f, --mirror, +refspec)    → 막음. --force-with-lease 는 허용
#   .env 류를 읽는 명령(cat·grep·source·< 등)      → 막음. .env.example 등 예시 파일과 'cp .env.example .env' 는 허용
#   .env 까지 훑는 재귀 검색(grep -r·-d recurse, rg --hidden·--no-ignore·-u, git grep --no-index, find -exec cat) → 막음.
#     grep -r·find -exec·rg -g 는 --include·-name·glob 이 .env 류(SECRET_SAMPLES)와 맞지 않을 때만 허용. 긴 옵션 줄임(--recur·--mir)도 같은 옵션으로 본다
#     find 식은 가지(-o·',')마다 첫 동작(-delete·-exec) 앞 조건만 치고, 괄호는 -name 만 묶은 꼴만 푼다(그 밖은 넓게 본다)
#   git 설정으로 켜는 강제 push(-c·--config-env·GIT_CONFIG_KEY_n·git config 의 remote.x.mirror, '+' 로 시작하는 remote.x.push) → 막음
#   보호 파일에 쓰는 명령(sed -i·>·tee·cp·mv·rm)   → 막음. lock 파일(uv.lock·pnpm-lock.yaml)·생성 API 타입(guard-files.sh 와 같은 대상)
# 줄바꿈·서브셸·명령 치환($(...), `...`, 따옴표 안 포함)도 각각 한 명령으로 보고, heredoc 본문은 데이터라 검사하지 않는다.
# 셸에 넘긴 문자열·입력(bash -c '…', eval, su -c, watch, trap, find -exec sh -c, bash <<< '…', bash <<EOF·cat <<EOF | sh,
# bash /dev/stdin, eval "$(cat <<EOF …)")도 명령으로 본다. $'…'(\x2e 등)는 풀어서 본다. 셸에 파이프로 넘긴 입력은 echo·printf·cat 파일의
# 아는 글만 허용하고(그 글을 명령으로 본다), 그 밖(curl … | sh, … | cat | sh)은 막는다. 펼치기가 5단을 넘거나 검사가 10초를 넘으면 막는다.
# 명령을 대신 실행하는 도구(uv run·pnpm exec·npx)는 하위 명령 뒤 인자의 앞 몇 자리부터를 각각 명령으로 본다(옵션 값을 다 몰라도). fd -x 는 find -exec 처럼 본다.
# xargs 로 넘긴 목록은 내용을 아는 것(echo·printf 의 글을 xargs 처럼 나눈 것, find 가 고른 파일 → find -exec 로 바꿔 본다)과
# .env 를 내지 않는 목록(git ls-files·git grep -l·git diff --name-only, ls, fd, grep -l·rg -l)만 허용한다.
# 그 밖의 목록(cat list | xargs, xargs -a, grep -o 출력)으로 읽거나 쓰거나 셸에 넘기면 막는다.
# find -exec 가 고른 파일({})에 쓰면(sed -i·cp x {}·mv {}) -name 이 보호 파일과 맞을 수 있고 찾는 경로가 보호 파일에 닿을 때 막는다.
# rg 의 설정 파일(RIPGREP_CONFIG_PATH)은 앞에 붙이든 export·declare 로 내보내든 명령 어디서 정하면 rg 를 막는다.
# 셸이 실행하는 스크립트 파일(bash x.sh·source x.sh·bash < x.sh·./x.sh·cat x.sh | sh·bash <(echo …))은 내용을 명령으로 본다(위치 인자 $1 을 채워서).
#   커밋된 파일과 설치된 프로그램·셸 설정(/usr/bin, ~/.bashrc 등 저장소·임시 디렉터리·홈의 점 아닌 경로 밖)은 보지 않는다. 같은 스크립트는 한 번만 펼친다.
#   이 명령이 쓴 파일은 쓴 내용(echo·printf·heredoc·cat·cp)으로 보고, 내용을 모르면(curl -o x.sh) 막는다. 펼치기에 5초를 넘기면 더 펼치지 않는다.
# 명령 안에서 정한 변수(f=.env; cat $f, for·read·printf -v·배열, ${f:-…}·${f%…}·${f/…} 등)와 출력을 아는 명령 치환($(echo .env))은
#   값을 넣어 본다(조건부로 정하면 가능한 값 모두). 명령 안에서 정의한 별칭·함수는 부르는 곳에서 인자를 채운 본문을 명령으로 본다.
# parallel·sem 은 템플릿에 입력(::: 값·파이프 목록)을 붙인 명령으로(xargs 처럼), ssh 는 원격 명령·ProxyCommand·표준 입력을 명령으로 본다.
# 인터프리터 인라인 코드(python -c·node -e·perl -e·awk·heredoc·here-string·파이프로 넘긴 코드)에 .env 류 경로나 dotenv 로드가 보이면,
#   그리고 --env-file .env 는 읽는 것으로 본다. 출력 프로세스 치환 안의 셸(… > >(bash))은 모르는 입력이라 막는다.
# 래퍼(timeout 5·nice -n 5·env -u X·sudo -u u 등)는 옵션·인자까지 걷어 내고, glob(.env*)은 맞는 파일까지 보며,
# 상대 경로는 훅 입력의 cwd 에서 명령 중 cd 를 따라간 디렉터리 기준으로 본다. 서브셸이 끝나면 cd·변수를 되돌리고 cd -·pushd·popd 도 따른다.
# 함수 본문(정의만 하고 부르지 않을 수 있다) 안의 쓰기·대입·cd 는 if 안처럼 조건부로 본다.
# cd 의 성공이 불확실하면(|| 뒤, 파이프 안, 없는 디렉터리로 cd 한 뒤 ';') 이전·이후 디렉터리를 모두 기준으로 본다.
# 보호 디렉터리(또는 그 상위)를 재귀 삭제·이동·find -delete 하거나 그 안으로 재귀 복사하면 막는다.
# 한 명령 줄에 차단과 rm -rf 확인이 같이 있으면 차단이 우선한다.
#   rm 에 r·f 옵션이 함께 있음                     → 사용자에게 확인(ask)
# 한계: 명령 밖에서 정한 변수·별칭·함수, 명령 출력으로 정한 값(f=$(ls -a | grep env); eval "$(…)"·source <(kubectl …) 처럼
#       출력을 모르는 치환), 이 명령이 모르는 방법으로 만든 스크립트(tar x 뒤 bash x.sh), 커밋된 스크립트의 내용,
#       인터프리터의 스크립트 파일(python x.py)·이어 붙여 만든 경로('.e'+'nv')·암묵적으로 .env 를 읽는 도구(pydantic-settings,
#       docker compose config), package.json scripts·Makefile, 목록에 없는 프로그램으로 쓰는 것, ssh -F 설정 파일의 ProxyCommand,
#       주석 안의 따옴표로 줄이 묶이는 경우까지는 못 잡는다. 함수·별칭은 이름마다 5번·모두 100번까지만 펼친다.
#       SECRET_SAMPLES 에 없는 이름(.env.foo)과만 맞는 --include 패턴도 못 잡는다.
#       "$(…)" 안의 따옴표 문맥은 따로 보되, 치환 안 case 패턴의 ')' 는 치환 끝으로 잘못 셀 수 있다 — 그래서 따로 보는 해석과
#       안 보는 해석 중 하나라도 따옴표·주석 안이면 '<<' 를 heredoc 으로 보지 않는다(본문을 명령으로 남겨 막는 쪽).
#       반대로 작은따옴표 안의 $(...)·`...`(실행되지 않는 문자열)도 치환으로 보고 막는다 — 따옴표 추적은 $'...'·heredoc·주석과
#       얽혀 우회가 생기기 쉬워서, 오탐(과하게 막음)을 택했다. 막히면 문자열을 파일로 쓰거나 표현을 바꾼다.
#       최종 방어는 CI(uv sync --locked·pnpm install --frozen-lockfile·API 타입 drift 검사)와 브랜치 보호다.
# 판정 규칙은 test-hooks.sh 가 검사한다 — 규칙을 바꾸면 그 사례도 같이 고친다.
set -u
. "$(dirname "$0")/lib.sh"

cmd=$(tool_input command) || fail_closed

verdict=$(CMD="$cmd" HOOK_INPUT="$hook_input" HOOK_DIR="$(dirname "$0")" python3 - <<'PY' 2>/dev/null || echo "parse-error"
import fnmatch, glob, itertools, json, os, re, shlex, signal, subprocess, time

STARTED = time.monotonic()

if hasattr(signal, "SIGALRM"):
    signal.alarm(10)  # 검사가 10초 안에 끝나지 않으면 죽어서 parse-error 로 막는다(훅 타임아웃은 통과로 처리된다)

try:
    cwd = json.loads(os.environ.get("HOOK_INPUT") or "{}").get("cwd") or os.getcwd()
except ValueError:
    cwd = os.getcwd()
cwd = os.path.realpath(cwd)
bases = {cwd}  # 지금 명령의 상대 경로 기준 디렉터리(불확실하면 여럿)


def git_top(path):
    try:
        return os.path.realpath(subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"],
                                               capture_output=True, text=True, check=True).stdout.strip())
    except (subprocess.CalledProcessError, OSError):
        return None


# 훅 cwd 가 저장소 밖이어도 'cd 저장소 && ...' 를 볼 수 있게 훅 스크립트 위치로 대신 정한다
TOP = git_top(cwd) or git_top(os.environ.get("HOOK_DIR") or ".")

SEPARATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "\n", "(", ")"}
REDIRECTS = {"<", "<<<", ">", ">>", ">|", "&>", "&>>", "<>", ">&", "<&"}
READ_REDIRECTS = {"<", "<<<", "<>"}
WRITE_REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<>"}
READERS = {"cat", "tac", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag", "awk", "gawk",
           "sed", "cut", "sort", "uniq", "nl", "od", "xxd", "hexdump", "strings", "base64", "bat", "batcat",
           "source", ".", "diff", "cmp", "comm", "paste", "jq", "yq", "vi", "vim", "nano", "view", "wc", "column"}
COPIERS = {"cp", "mv", "scp", "rsync", "install", "ln"}
# 문자열·표준 입력으로 받은 명령을 실행하는 셸(bash -c …, echo … | sh, bash <<EOF)
SHELLS = {"sh", "bash", "rbash", "dash", "zsh", "ksh", "mksh", "ash", "yash", "fish", "csh", "tcsh"}
# 명령을 대신 실행하는 도구(uv run pytest, pnpm exec x, npx x): 옵션(값 포함)을 걷어 내면 실제 명령이다
RUNNERS = {"uv": ("run",), "poetry": ("run",), "pdm": ("run",), "pnpm": ("exec", "dlx"), "npm": ("exec",), "yarn": ("exec", "dlx"),
           "npx": (), "pnpx": (), "bunx": (), "uvx": ()}  # 빈 튜플은 하위 명령 없이 바로 실행
STDIN_PATHS = ("/dev/stdin", "-", "/dev/fd/0", "/proc/self/fd/0")  # source 가 이 경로를 받으면 표준 입력을 실행한다
# 셸 키워드 뒤가 실제 명령이다('then cat .env', 'do cat .env')
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "fi", "done", "esac"}
# 래퍼: (값을 받는 짧은 옵션, 값을 받는 긴 옵션, 명령 앞 필수 인자 수) — 'timeout 5 cat .env' 의 5 를 명령으로 보지 않게
WRAPPERS = {
    "sudo": ("ughpCDrtUT", {"--user", "--group", "--host", "--prompt", "--close-from", "--chdir", "--role", "--type", "--other-user"}, 0),
    "doas": ("uC", set(), 0),
    "env": ("uCS", {"--unset", "--chdir", "--split-string"}, 0),
    "nice": ("n", {"--adjustment"}, 0),
    "timeout": ("sk", {"--signal", "--kill-after"}, 1),
    "xargs": ("aEdILnPs", {"--arg-file", "--delimiter", "--max-lines", "--max-args", "--max-procs", "--max-chars"}, 0),  # --replace·--eof 는 값을 붙여서만 받는다
    "stdbuf": ("ioe", {"--input", "--output", "--error"}, 0),
    "ionice": ("cnp", {"--class", "--classdata", "--pid"}, 0),
    "exec": ("a", set(), 0),
    "time": ("fo", {"--format", "--output"}, 0),
    "command": ("", set(), 0), "nohup": ("", set(), 0), "setsid": ("", set(), 0), "builtin": ("", set(), 0),
}
# 생성 API 타입 폴더(openapi-typescript 로만 만든다, H7). guard-files.sh 와 같은 경로
GENERATED_DIR = "frontend/src/lib/api/generated"
LOCK_FILES = ("uv.lock", "pnpm-lock.yaml")
# 디렉터리째 지우거나 옮기면 안의 보호 파일도 사라진다(저장소 기준 경로 → 종류)
PROTECTED_TREES = {GENERATED_DIR: "generated", "backend/uv.lock": "lock", "frontend/pnpm-lock.yaml": "lock"}  # lock 은 파일이지만 상위 폴더째 지우기·옮기기를 잡으려고 넣는다
GLOB_CHARS = re.compile(r"[*?\[]")
COPY_RECURSIVE = re.compile(r"^-[a-zA-Z]*[rRa]")
PROTECTED_SAMPLES = ("schema.d.ts", "uv.lock", "pnpm-lock.yaml")  # find -name 패턴이 보호 파일에 닿는지 볼 대표 이름
# grep --include 패턴이 .env 류와 맞는지 볼 대표 이름(guard-secrets.sh 의 SECRETS 와 같게 + 흔한 백업 이름)
SECRET_SAMPLES = (".env", ".env.local", ".env.dev", ".env.development", ".env.prod", ".env.production", ".env.staging",
                  ".env.test", ".env.development.local", ".env.production.local", ".env.bak", ".env.backup", ".env.old")


def long_opt(arg, *names, min_len=4):
    """getopt_long 처럼 긴 옵션 줄임('--recur', '--mir')도 같은 옵션으로 본다. '=값' 은 떼고 비교"""
    key = arg.split("=", 1)[0]
    return key.startswith("--") and len(key) >= min_len and any(n.startswith(key) for n in names)


def glob_norm(pattern):
    """glibc glob 의 '[^a]'(부정)를 파이썬 fnmatch 의 '[!a]' 로"""
    return pattern.replace("[^", "[!")


def matches_secret(pattern, icase=False):
    """glob 패턴(경로면 마지막 조각)이 .env 류 이름과 맞을 수 있는지"""
    last = glob_norm(pattern).rstrip("/").rsplit("/", 1)[-1]
    if icase:
        return any(fnmatch.fnmatchcase(n.lower(), last.lower()) for n in SECRET_SAMPLES)
    return any(fnmatch.fnmatchcase(n, last) for n in SECRET_SAMPLES)


def scan(args, short_takes, long_takes, long_flags=()):
    """getopt 처럼 인자를 훑는다 → ([(옵션, 값)], 피연산자). 묶인 짧은 옵션('-id recurse')과 '=' 없는 긴 옵션의 값(다음 인자),
    '--' 뒤 피연산자를 구분한다. 긴 옵션은 long_takes 의 줄임(4글자 이상)도 값을 받는 것으로 본다.
    다만 값을 받지 않는 옵션 이름(long_flags)과 정확히 같으면 그것이 먼저다(getopt_long 은 정확히 같은 이름을 고른다)"""
    opts, operands, i = [], [], 0
    while i < len(args):
        a = args[i]; i += 1
        if a == "--":
            operands += args[i:]; break
        if a.startswith("--"):
            key, eq, value = a.partition("=")
            if not eq and key not in long_flags and long_opt(key, *long_takes) and i < len(args):
                value = args[i]; i += 1
            opts.append((key, value if (eq or value) else None))
        elif a.startswith("-") and a != "-":
            for k, c in enumerate(a[1:]):
                if c in short_takes:
                    value = a[k + 2:]
                    if not value and i < len(args):
                        value = args[i]; i += 1
                    opts.append(("-" + c, value)); break
                opts.append(("-" + c, None))
        else:
            operands.append(a)
    return opts, operands


# 값으로 받은 파일을 읽는 긴 옵션
FILE_OPTIONS = ("--file", "--from-file", "--to-file", "--files-from", "--files0-from", "--exclude-from", "--ignore-file")
NAME_OPTIONS = ("--exclude", "--include", "--ignore")  # 그 자체로 온전한 옵션(패턴)이라 --exclude-from 의 줄임이 아니다


def file_option(key):
    return key not in NAME_OPTIONS and long_opt(key, *FILE_OPTIONS)


PATTERN_TAKERS = ("-e", "--regexp", "-g", "--glob", "--iglob", "-r", "--replace")  # 다음 인자가 검색 패턴·치환 문자열이다


def file_option_values(args):
    """'--file=값' 꼴의 파일 읽기 옵션 값. '--' 뒤와 패턴 옵션의 값('grep -e --file=.env')은 옵션이 아니다"""
    values, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a == "--":
            break
        elif a in PATTERN_TAKERS:
            skip = True
        elif a.startswith("--") and "=" in a and file_option(a.split("=", 1)[0]):
            values.append(a.split("=", 1)[1])
    return values
FIND_ACTIONS = ("-delete", "-exec", "-execdir", "-ok", "-okdir")
REMOVERS = ("rm", "shred", "unlink", "rmdir")
# 파일 내용을 출력하지 않는 메타데이터 명령(find -exec 에서 허용). 해시는 내용이 아니라 요약값만 낸다
# du·wc 는 --files0-from 으로 파일 목록을 읽어 그 줄을 오류 메시지로 낸다 → 그 옵션이 있으면 허용하지 않는다.
# file 은 -f·-m 이 같은 문제를 일으키고 값 붙여 쓰기가 많아 넣지 않는다
NON_READERS = ("chmod", "chown", "chgrp", "touch", "ls", "stat", "sha256sum", "sha1sum", "md5sum", "du", "wc")


def non_reader(command):
    """find -exec 명령이 파일 내용을 내지 않는 메타데이터 명령인지"""
    prog = (command[:1] or [""])[0].rsplit("/", 1)[-1]
    return prog in NON_READERS and not any(long_opt(a.split("=", 1)[0], "--files0-from", "--files-from", min_len=7) for a in command[1:])


def find_parse(args):
    """find 식을 가지(-o·',')로 나눠 동작(-delete·-exec)이 있는 가지만 돌려준다 → (경로, 넓음, 가지 목록).
    가지마다 첫 동작 앞의 조건만 친다(find 는 왼쪽부터 평가해 동작 뒤 조건은 거르지 못한다). 괄호·부정이 있으면 넓게 본다"""
    fargs = args[next((k for k, a in enumerate(args) if a not in ("-L", "-H", "-P")), len(args)):]  # 앞 옵션은 경로가 아니다
    split = next((k for k, a in enumerate(fargs) if a[:1] in "-(!,"), len(fargs))
    paths, expr = fargs[:split] or ["."], fargs[split:]  # 경로를 빼면 현재 디렉터리
    wide = any(a in ("!", "-not", "-regex", "-iregex", "-path", "-ipath", "-wholename", "-iwholename") for a in expr)
    if any(a in ("(", ")") for a in expr):
        # 괄호는 '( -name a -o -name b ) -delete' 꼴만 푼다: 첫 동작 앞이 -name·-iname 과 -o·-a 뿐이면 한 가지로 본다
        k = next((k for k, a in enumerate(expr) if a in FIND_ACTIONS), len(expr))
        cond, j, ok = expr[:k], 0, True
        while j < len(cond):
            if cond[j] in ("(", ")", "-o", "-or", "-a", "-and"):
                j += 1
            elif cond[j] in ("-name", "-iname") and j + 1 < len(cond):
                j += 2
            else:
                ok = False; break
        depth, top_or = 0, False  # 괄호 밖 -o·',' 를 지우면 조건 없는 가지가 앞 조건을 물려받는다 → 넓게 본다
        for a in cond:
            depth += {"(": 1, ")": -1}.get(a, 0)
            top_or |= depth == 0 and a in ("-o", "-or", ",")
        if not ok or top_or or any(a in ("(", ")") for a in expr[k:]):
            wide = True
        expr = [a for a in cond if a not in ("(", ")", "-o", "-or", "-a", "-and")] + expr[k:]
    # -exec 명령은 끝(';' 또는 '{}' 바로 뒤 '+')까지 한 덩어리다 — 그 안의 ','·'-o'·'+' 로 가지를 자르지 않는다
    tokens, j = [], 0
    while j < len(expr):
        if expr[j] in FIND_ACTIONS[1:]:
            end = next((m for m in range(j + 1, len(expr)) if expr[m] in (";", "\\;") or expr[m] == "+" and expr[m - 1] == "{}"), len(expr))
            tokens.append(tuple(expr[j:end + 1])); j = end + 1
        else:
            tokens.append(expr[j]); j += 1
    branches, cur = [], []
    for a in tokens + ["-o"]:
        if isinstance(a, tuple):
            cur.append(a[0]); cur.append(a)
        elif a in ("-o", "-or", ","):
            if any(t in FIND_ACTIONS for t in cur):
                k = next(k for k, t in enumerate(cur) if t in FIND_ACTIONS)
                cond, action = cur[:k], cur[k:]
                names = [(b, a == "-iname") for a, b in zip(cond, cond[1:]) if a in ("-name", "-iname")]
                command = []
                if action[0] != "-delete":
                    chunk = action[1]
                    command = unwrap(list(chunk[1:-1] if chunk[-1] in (";", "\\;", "+") else chunk[1:]))[0]
                branches.append({"names": names, "empty": "-empty" in cond,
                                 "dirs": any(a == "-type" and b == "d" for a, b in zip(cond, cond[1:])),
                                 "files": any(a == "-type" and b == "f" for a, b in zip(cond, cond[1:])),
                                 "action": action[0], "command": command})
            cur = []
        else:
            cur.append(a)
    return paths, wide, branches


def names_miss(names, samples):
    """-name 조건이 있고 그 무엇도 samples 와 맞지 않는다"""
    return bool(names) and not any(fnmatch.fnmatchcase(n.lower() if icase else n, glob_norm(p).lower() if icase else glob_norm(p))
                                   for p, icase in names for n in samples)


def copy_target(prog, args):
    """cp·mv·ln·install 의 -t DIR·-tDIR·--target-directory[=]DIR 값(rsync·scp 의 -t 는 다른 뜻) → (값, 값이 따로 온 인자 위치 또는 None)"""
    if prog not in ("cp", "mv", "ln", "install"):
        return None, None
    for k, a in enumerate(args):  # '--' 뒤도 본다(예전 판정과 같게, 막는 쪽으로)
        if (a == "-t" or a.startswith("--") and "=" not in a and long_opt(a, "--target-directory", min_len=5)) and k + 1 < len(args):
            return args[k + 1], k + 1
        if "=" in a and long_opt(a, "--target-directory", min_len=5):
            return a.split("=", 1)[1], None
        if a.startswith("-t") and len(a) > 2:
            return a[2:], None
    return None, None


def value_option(prog, arg):
    """복사 명령에서 arg 가 다음 인자를 값으로 받는 옵션인지('-S'·'-fS'·'--suffix'·'--suf'). '=값'·붙인 값이면 아니다"""
    short, longs = {"cp": ("St", ("--suffix", "--target-directory", "--sparse", "--no-preserve")),
                    "mv": ("St", ("--suffix", "--target-directory")), "ln": ("St", ("--suffix", "--target-directory")),
                    "install": ("Stgmo", ("--suffix", "--target-directory", "--group", "--mode", "--owner", "--strip-program")),
                    "scp": ("cFiJloPS", ()), "rsync": (RSYNC_SHORT_TAKES, RSYNC_LONG_TAKES)}.get(prog, ("", ()))
    if arg.startswith("--"):
        # 값 옵션 이름의 앞부분과 똑같은 플래그(install --strip, rsync --group 등)는 getopt_long 이 플래그로 고른다
        flags = RSYNC_LONG_FLAGS if prog == "rsync" else ("--strip",) if prog == "install" else ()
        return "=" not in arg and arg not in flags and long_opt(arg, *longs)
    if not re.fullmatch(r"-[a-zA-Z0-9@]+", arg):
        return False
    first = next((k for k, c in enumerate(arg[1:], 1) if c in short), None)
    return first == len(arg) - 1


def recursive_secret_read(prog, args):
    """재귀 검색이 .env 까지 읽는지. rg·ag 는 숨김·.gitignore 파일(.env)을 기본으로 건너뛰지만 그 옵션을 끄면 읽고,
    grep -r 은 기본으로 .env 까지 읽으므로 --include 로 .env 가 아닌 파일만 고를 때만 허용한다"""
    unhide = ("--hidden", "--no-ignore", "--no-ignore-vcs", "--no-ignore-dot", "--unrestricted", "--skip-vcs-ignores",
              "--all-types", "--search-zip")
    # rg: -u(unrestricted)·-.(hidden). -g·--glob·--iglob 는 ignore 규칙보다 앞서서('rg -g "*" KEY' 는 .env 도 읽는다)
    # 제외('!...')가 아니면서 .env 류와 맞을 수 있는 glob 은 막는다. rg 는 긴 옵션 줄임을 받지 않는다
    if prog == "rg":
        ropts, _ = scan(args, "ABCdeEfgjmMrtT", ("--glob", "--iglob", "--regexp", "--file", "--type", "--type-not", "--max-count",
                                                 "--context", "--after-context", "--before-context", "--max-depth", "--threads", "--replace"))
        if any(k in unhide or k in ("-u", "-.") for k, _ in ropts) or any(
                k in ("-g", "--glob", "--iglob") and v and not v.startswith("!") and any(matches_secret(p, icase=k == "--iglob") for p in braces(v))
                for k, v in ropts):
            return True
    # ag 는 getopt_long 이라 줄임(--hi)도 받는다
    if prog == "ag" and any(long_opt(a, *unhide, min_len=4) or short_flags(a, "uU", "ABCGgmp") for a in args):
        return True
    # grep: -r·-R·--recursive·-d recurse·--directories=recurse(줄임 포함)는 .env 까지 읽는다.
    # --include 로 .env 가 아닌 파일만 고를 때만 허용한다. 옵션 값(-e --include=..)·'--' 뒤 인자는 include 가 아니다
    if prog in ("grep", "egrep", "fgrep", "rgrep"):
        gopts, _ = scan(args, "ABCDdefm", ("--regexp", "--file", "--after-context", "--before-context", "--context", "--devices",
                                           "--directories", "--max-count", "--include", "--exclude", "--exclude-dir", "--exclude-from",
                                           "--label", "--binary-files"), long_flags=("--binary",))
        recursive_grep = prog == "rgrep" or any(k in ("-r", "-R") or long_opt(k, "--recursive", "--dereference-recursive", min_len=5)
                             or (k == "-d" or long_opt(k, "--directories", min_len=4)) and v and len(v) >= 3 and "recurse".startswith(v)
                             for k, v in gopts)
        includes = [v or "" for k, v in gopts if long_opt(k, "--include", min_len=5)]
        if recursive_grep and (not includes or any(is_secret_env(p) or matches_secret(p) for i in includes for p in braces(i))):
            return True
    return False


# rsync 에서 값을 받는 옵션. 값은 '-' 로 시작해도 값이다('--exclude -n' 의 -n 은 dry-run 이 아니다)
RSYNC_SHORT_TAKES = "eBTfM@"
RSYNC_LONG_TAKES = ("--exclude", "--include", "--filter", "--rsh", "--rsync-path", "--log-file", "--log-file-format", "--temp-dir",
                    "--compare-dest", "--link-dest", "--copy-dest", "--backup-dir", "--suffix", "--files-from", "--exclude-from",
                    "--include-from", "--block-size", "--modify-window", "--info", "--debug", "--chmod", "--chown", "--usermap",
                    "--groupmap", "--out-format", "--password-file", "--partial-dir", "--max-size", "--min-size", "--max-delete",
                    "--max-alloc", "--timeout", "--contimeout", "--bwlimit", "--port", "--sockopts", "--outbuf", "--remote-option",
                    "--checksum-choice", "--compress-choice", "--compress-level", "--skip-compress", "--iconv", "--write-batch",
                    "--only-write-batch", "--read-batch", "--protocol", "--checksum-seed", "--address", "--stop-after", "--stop-at",
                    "--early-input", "--copy-as", "--zc", "--cc", "--log-format", "--zl", "--time-limit")
RSYNC_LONG_FLAGS = ("--checksum", "--partial", "--backup", "--compress", "--group")  # 값을 받는 옵션의 앞부분과 같지만 그 자체는 값이 없다


def short_flags(arg, flags, takes_value=""):
    """묶인 짧은 옵션('-nU', '-tpy')에서 flags 중 하나가 있는지. 값을 받는 옵션 뒤의 글자는 값이라 보지 않는다"""
    if not arg.startswith("-") or arg.startswith("--"):
        return False
    for c in arg[1:]:
        if c in flags:
            return True
        if c in takes_value:
            return False
    return False


def shell_state(line, index, subst=True):
    """line[:index] 를 셸처럼 훑어 index 에서의 상태 → (따옴표, 주석 안인지, '((' 깊이, '${' 깊이).
    - subst 면 명령 치환($(…)·`…`) 안은 따옴표 문맥을 새로 시작한다("$(echo "'")" 의 ' 는 큰따옴표 안 문자열이다)
    - 작은따옴표 안은 아무것도 세지 않는다. $'…'(ANSI-C)은 역슬래시 이스케이프를 따른다($'\\'' 는 닫힌 문자열 하나)
    - 역슬래시로 이스케이프한 글자(공백 포함)는 단어를 끊지 않는다
    - '#' 는 단어 첫 글자이고 '${…}' 밖일 때만 주석을 연다(${a:- #} 의 # 는 값이다)
    - 큰따옴표 안의 '((·${' 도 센다(확장으로 보는 쪽이 heredoc 을 덜 인정해 막는 쪽이다)"""
    quote, i, boundary = None, 0, True
    arith, params = 0, []  # params: 각 '${' 를 연 따옴표 문맥 — 같은 문맥의 '}' 만 닫는다("${HOME}" 는 닫히고 ${a:-"}"} 의 안쪽 } 는 아니다)
    frames = []  # 열린 명령 치환마다 [바깥 따옴표 문맥, 괄호 깊이 또는 '`']
    while i < index:
        c = line[i]
        if quote == "'":
            quote = None if c == "'" else quote
        elif quote == "$'":
            if c == "\\":
                i += 1
            elif c == "'":
                quote = None
        elif c == "\\":
            i, boundary = i + 2, False
            continue
        elif line.startswith("$$", i):
            i += 2  # $$(PID) 뒤의 '{' 는 확장이 아니다($${)
            continue
        elif quote is None and line.startswith("$'", i):
            quote, i, boundary = "$'", i + 2, False
            continue
        elif subst and line.startswith("$(", i) and not line.startswith("$((", i):
            frames.append([quote, 1]); quote, i, boundary = None, i + 2, True
            continue
        elif subst and c == "`":
            if frames and frames[-1][1] == "`" and quote is None:
                quote = frames.pop()[0]
            else:
                frames.append([quote, "`"]); quote = None
            i, boundary = i + 1, True
            continue
        elif c == '"':
            quote = None if quote == '"' else '"' if quote is None else quote
        elif c == "'" and quote is None:
            quote = "'"
        elif c == "#" and boundary and quote is None and not params:
            return quote, True, arith, len(params)
        elif line.startswith("((", i):
            arith += 1; i += 1
        elif line.startswith("))", i) and arith:
            arith -= 1; i += 1
        elif c in "()" and quote is None and frames and frames[-1][1] != "`":
            frames[-1][1] += 1 if c == "(" else -1
            if not frames[-1][1]:
                quote = frames.pop()[0]
        elif line.startswith("${", i):
            params.append((quote, i + 2)); i += 1
        elif c == "}" and params and params[-1][0] == quote and (
                quote is None or not re.search(r"['\"`]|\$\(", line[params[-1][1]:i])):
            # 큰따옴표 안의 ${…} 는 안쪽에 따옴표·백틱·$( 가 없을 때만 닫는다 — 그 안의 '}' 는 bash 가 따로 묶어 확장을 닫지 않는다
            params.pop()
        boundary = quote is None and c in " \t;&|()"
        i += 1
    return quote, False, arith, len(params)


def states(line, index):
    """명령 치환 안의 따옴표 문맥을 따로 보는 해석과 안 보는 해석 둘 다. 아래 판정은 어느 한쪽이라도 그렇다면 그렇다고 본다
    ('<<' 를 heredoc 으로 덜 인정해 본문을 명령으로 남기는 쪽이 막는 쪽이다. case 패턴의 ')' 처럼 치환 끝을 잘못 셀 수 있다)"""
    return [shell_state(line, index, subst) for subst in (True, False)]


def quoted_at(line, index):
    """line[index] 가 따옴표 문자열 안인지"""
    return any(s[0] is not None for s in states(line, index))


def in_comment(line, index):
    """line[index] 가 셸 주석 안인지"""
    return any(s[1] for s in states(line, index))


def in_arith(line, index):
    """line[index] 가 닫히지 않은 '((' 안(산술식)이나 '${' 안(매개변수 확장: ${a#<<EOF})인지"""
    return any(arith > 0 or param > 0 for _, _, arith, param in states(line, index))


def strip_heredocs(text, run_all=False):
    """heredoc 본문은 명령이 아니라 데이터다 — 본문 단어(.env 언급 등)로 오탐하지 않게 뺀다.
    다만 구분자를 따옴표로 감싸지 않은 heredoc 은 셸이 본문의 명령 치환을 실행하므로 그 본문은 따로 돌려준다"""
    out, expanded, pending = [], [], []
    lines = text.split("\n")
    for n, line in enumerate(lines):
        if pending:
            delimiter, quoted, run, body = pending[0]
            if line.strip() == delimiter:
                pending.pop(0)
                continue
            HEREDOCS[body].append(line)
            if run:
                out.append(line)  # 셸이 실행하는 본문은 명령이다. 그 안의 '<<' 는 새 heredoc 으로 보지 않는다(본문을 빼지 않는 쪽)
            elif not quoted:
                expanded.append(line)
            continue
        # '<<' 앞에 주석을 열 수 있는 '#'(단어 첫 글자, 따옴표 밖)가 있으면 주석인지 확장 값인지(${a:- #}, $${ # })
        # 판정이 틀릴 수 있다. 어느 쪽으로 틀려도 다음 줄을 heredoc 본문으로 잘못 뺄 수 있으므로, 여기부터는 빼지 않고 전부 명령으로 본다
        first = line.find("<<")
        if first > 0 and any(c == "#" and (i == 0 or line[i - 1] in " \t;&|()") and any(q is None for q, *_ in states(line, i))
                             for i, c in enumerate(line[:first])):
            out += lines[n:]
            break
        out.append(line)
        # 셸에 넘긴 heredoc('bash <<EOF', 'cat <<EOF | sh', eval "$(cat <<EOF")의 본문은 그 셸이 실행하는 명령이다.
        # 줄이 파이프(|·|&·줄 잇기)로 끝나면 본문 뒤 줄의 명령(셸일 수 있다)이 본문을 받는다 → 이때도 본문을 명령으로 남긴다
        run = run_all or runs_shell(line) or bool(re.search(r"((?<!\|)\||\|&|\\)\s*$", line))
        # 구분자는 셸 단어 전체다('END-TEXT', E"OF", \EOF). 따옴표·역슬래시가 섞이면 본문을 치환하지 않는다
        found = [m for m in re.finditer(r"(?<!<)<<(?!<)-?[ \t]*((?:[^\s;&|<>()'\"\\]|\\.|'[^']*'|\"[^\"]*\")+)", line)
                 if not quoted_at(line, m.start()) and not in_arith(line, m.start()) and not in_comment(line, m.start())
                 and not re.fullmatch(r"\d+|=.*", m.group(1))]  # 따옴표 안·산술식($((1<<2))·((a<<=1)))의 '<<' 는 heredoc 이 아니다
        pending = []
        for m in found:
            HEREDOCS.append([])
            pending.append((re.sub(r"['\"\\]", "", m.group(1)), bool(re.search(r"['\"\\]", m.group(1))), run, len(HEREDOCS) - 1))
        # 구분자를 번호 붙은 자리표시(__HEREDOCn__)로 바꿔 둔다 — 본문을 받는 명령(cat > x.sh <<EOF, python3 - <<EOF)이 그 본문을 찾는다
        for m, (*_, body) in reversed(list(zip(found, pending))):
            line = line[:m.start(1)] + f"__HEREDOC{body}__" + line[m.end(1):]
        out[-1] = line
    return "\n".join(out), "\n".join(expanded)


SUBSTS = []  # 자리표시 번호 → (여는 꼴 '$('·'`'·'<('·'>(', 안쪽 명령)
OUTPUT_SUBSTS = set()  # 출력 프로세스 치환 >(…) 의 안쪽 명령(앞 명령의 출력을 표준 입력으로 받는다)
HEREDOCS = []  # heredoc 본문(줄 목록). 구분자 자리표시 __HEREDOCn__ 의 n
PRE_BLOCKS = []  # 세그먼트를 보기 전에 정한 차단 판정
FUNCS = {}  # 명령 안에서 정의한 셸 함수 → 본문


def placeholder(opener, body):
    SUBSTS.append((opener, body))
    return f"__SUBST{len(SUBSTS) - 1}__"


def substitutions(text):
    """$(...)·`...`·<(...) 의 안쪽 명령을 따옴표와 상관없이 꺼낸다(괄호 짝 맞춤). 바깥은 번호 붙은 자리표시(__SUBSTn__)로 바꾼다 —
    자리표시는 앞뒤 글자와 한 낱말로 남아(.e$(echo n)v) 출력을 아는 치환(echo·printf)은 나중에 값으로 바꿔 본다"""
    inner, outer, i = [], [], 0
    while i < len(text):
        if text.startswith("$(", i) or text.startswith("<(", i) or text.startswith(">(", i):
            depth, j = 1, i + 2
            while j < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            inner.append(text[i + 2:j - 1]); outer.append(placeholder(text[i:i + 2], inner[-1]))
            if text.startswith(">(", i):
                OUTPUT_SUBSTS.add(inner[-1])
            i = j
        elif text[i] == "`":
            j = text.find("`", i + 1)
            j = len(text) if j < 0 else j
            inner.append(text[i + 1:j]); outer.append(placeholder("`", inner[-1])); i = j + 1
        else:
            outer.append(text[i]); i += 1
    return inner, "".join(outer)


OPERATORS = sorted(["&&", "||", ";;", "|&", ">>", "&>>", "&>", ">|", "<<<", "<<", ">&", "<&", "<>",
                    ";", "&", "|", "<", ">", "(", ")", "\n"], key=len, reverse=True)


def split_operators(token):
    """shlex 는 붙은 구두점(';(' 등)을 한 토큰으로 준다 — 셸 연산자 단위로 다시 나눈다"""
    parts, i = [], 0
    while i < len(token):
        op = next(o for o in OPERATORS if token.startswith(o, i)) if any(token.startswith(o, i) for o in OPERATORS) else token[i]
        parts.append(op); i += len(op)
    return parts


PUNCTUATION = ";&|<>()\n"
LITERAL = {c: chr(0xE000 + ord(c)) for c in PUNCTUATION}  # 인용·이스케이프된 구두점 자리표시(사용자 영역 문자)
UNLITERAL = str.maketrans({v: k for k, v in LITERAL.items()})
PROTECT = str.maketrans(LITERAL)  # 만든 명령의 구두점 인자를 연산자로 읽지 않게


def protect_literals(text):
    """따옴표 안이나 백슬래시 뒤의 구두점은 연산자가 아니라 인자다(grep ';' .env, find -exec rm {} 백슬래시;).
    shlex 는 따옴표를 벗긴 뒤 연산자와 구분하지 못하므로 토큰화 전에 자리표시로 바꿔 둔다"""
    out, quote, i = [], None, 0
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'" and text.startswith("\n", i + 1):
            i += 2  # 줄 잇기: bash 처럼 두 글자를 지운다
            continue
        if c == "\\" and quote != "'" and i + 1 < len(text) and text[i + 1] in LITERAL:
            out.append(LITERAL[text[i + 1]]); i += 2
            continue
        if c == "\\" and quote != "'" and i + 1 < len(text):
            out.append(text[i:i + 2]); i += 2
            continue
        if quote is None and text.startswith("$'", i):  # $'…' 는 이스케이프를 푼 작은따옴표 문자열이다($'\x2eenv' 는 .env)
            j = i + 2
            while j < len(text) and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            body = "".join(LITERAL.get(x, x) for x in ansi_c(text[i + 2:j]))
            out.append("'" + body.replace("'", "'\"'\"'") + "'"); i = j + 1
            continue
        if quote is None and text.startswith('$"', i):
            i += 1  # $"…"(번역 문자열)는 큰따옴표 문자열이다
            continue
        if quote:
            quote = None if c == quote else quote
            out.append(LITERAL.get(c, c) if quote else c)
        else:
            quote = c if c in "'\"" else None
            out.append(c)
        i += 1
    return "".join(out)


ANSI_C = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
          "\\": "\\", "'": "'", '"': '"', "?": "?"}


def ansi_c(body):
    """$'…' 안의 이스케이프를 bash 처럼 푼다(\\n·\\x2e·\\056·\\u002e·\\cA)"""
    def one(m):
        e = m.group(1)
        try:
            if e[0] in "xuU" and len(e) > 1:
                return chr(int(e[1:], 16))
            if e[0] in "01234567":
                return chr(int(e, 8) & 0xFF)
        except ValueError:
            return ""
        if e[0] == "c" and len(e) > 1:
            return chr(ord(e[1]) & 0x1F)
        return ANSI_C.get(e, "\\" + e)
    return re.sub(r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|c.|.)", one, body, flags=re.S)


def tokenize(text):
    """셸 토큰. 인용된 구두점은 자리표시 그대로 둔다 — 구분자를 나눈 뒤 되돌린다"""
    lexer = shlex.shlex(protect_literals(text), posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = []
        for t in lexer:
            tokens.extend(split_operators(t) if t and all(c in PUNCTUATION for c in t) else [t])
        return tokens
    except ValueError:
        return text.replace("\n", " ; ").split()


GROUPS = itertools.count(1)
GROUP_TEXT, MAYBE_BODIES = {}, set()  # 묶음 번호 → 펼친 글, 조건부 자리(함수 본문·if 안)에서 나온 치환 본문


def commands(text, depth=0, run=False):
    """명령 하나하나를 (앞 구분자, 토큰 목록, 묶음 번호)로 나눈다 — 구분자·줄바꿈·서브셸·명령 치환 안쪽까지.
    묶음 번호는 바깥 명령이 0, 명령 치환은 하나마다 새 번호다(그 안의 cd 를 따로 따라가려고)"""
    group = next(GROUPS) if depth else 0
    GROUP_TEXT[group] = text
    body, expanded = strip_heredocs(text, run)
    inner, outer = substitutions(body)
    inner += substitutions(expanded)[0]  # 따옴표 없는 heredoc 본문의 $(...)·`...` 는 실행된다
    define_functions(outer)
    segs, sep, cur = [], "", []
    for t in tokenize(outer):
        if t in SEPARATORS:
            segs.append((sep, cur, group)); sep, cur = t, []
        else:
            cur.append(t)  # 인용된 구두점은 아직 자리표시 — 리다이렉트 판정 뒤 되돌린다
    segs.append((sep, cur, group))
    scripts = [x for _, seg, _ in segs for words in [split_redirects(seg)[0]]
               for x in shell_scripts(words) + (herestrings(seg) if program(words) in SHELLS | {"source", "."} else [])]
    if inner or scripts:
        if depth >= 5:
            raise RecursionError("too deep")  # 더 펼치지 못한 명령은 검사하지 못한 것이다 → parse-error 로 막는다
        # 바깥이 치환 결과를 명령으로 돌리면(eval "$(cat <<EOF …)") 치환 안 heredoc 본문도 명령이다
        runner = any(shell_scripts(w) or runs_input(w) for _, seg, _ in segs for w in [split_redirects(seg)[0]])
        for sub in inner:
            made = commands(sub, depth + 1, run or runner)
            # '… > >(bash)', 'tee >(sh)' — 출력 프로세스 치환 안의 셸은 앞 명령의 출력(내용을 모른다)을 실행한다
            if sub in OUTPUT_SUBSTS and made and runs_input(split_redirects(made[0][1])[0]):
                PRE_BLOCKS.append("piped-shell")
            segs.extend(made)
        for sub in scripts:
            segs.extend(commands(sub, depth + 1))
    return segs


def herestrings(seg):
    """'<<< 단어' 의 단어(셸에 넘기면 명령이다: bash <<< 'cat .env')"""
    return [seg[k + 1].translate(UNLITERAL) for k, t in enumerate(seg[:-1]) if t == "<<<"]


def made_segments(made, group):
    """만든 명령(xargs 가 인자를 붙인 꼴 등)을 검사할 세그먼트로 — 셸 문자열이면 그 안도 펼친다"""
    out = []
    for m in made:
        out.append((";", [w.translate(PROTECT) for w in m], group))
        for script in shell_scripts(m):
            out += commands(script, 1)
    return out


def split_redirects(seg):
    """리다이렉트는 명령 이름 앞에도 올 수 있다('< .env cat') — 떼어 내고 (단어, 읽는 대상, 쓰는 대상)을 돌려준다"""
    words, reads, writes, i = [], [], [], 0
    while i < len(seg):
        t = seg[i]
        if t in REDIRECTS:
            target = seg[i + 1].translate(UNLITERAL) if i + 1 < len(seg) else ""
            if t in READ_REDIRECTS:
                reads.append(target)
            if t in WRITE_REDIRECTS or (t == ">&" and not re.fullmatch(r"\d+-?|-", target)):
                writes.append(target)  # '>& 파일' 은 파일에 쓴다('>&2' 같은 fd 복제는 아니다)
            i += 2
            continue
        if t == "<<":  # heredoc 구분자(본문은 이미 뺐다)
            i += 2
            continue
        words.append(t.translate(UNLITERAL)); i += 1
    return words, reads, writes


def shell_call(cmd):
    """셸 호출의 옵션을 읽는다 → (-c 인지, -s 인지, 옵션 뒤 피연산자)"""
    args, i, inline, stdin, given = cmd[1:], 0, False, False, []
    while i < len(args) and args[i][:1] in ("-", "+") and args[i] not in ("-", "+"):
        a = args[i]; i += 1
        if a == "--":
            break
        if a.startswith("--"):
            key, eq, value = a.partition("=")
            if key in ("--command", "--init-command"):  # fish
                inline = True
                given += [value] if eq else []
            i += a in ("--rcfile", "--init-file")
            continue
        inline |= a[0] == "-" and bool(re.search("[cC]", a[1:]))  # fish -C(초기 명령). bash -C 는 noclobber 지만 넓게 본다
        stdin |= a[0] == "-" and "s" in a[1:]
        i += a[-1] in "oO"  # -o pipefail·-O extglob
    return inline, stdin, given + args[i:]


def shell_scripts(words):
    """다른 셸에 문자열로 넘긴 명령('bash -c …'·'eval …'·'su -c …'·'watch …'·'find -exec sh -c …') — 그 문자열도 명령이다.
    셸 옵션을 잘못 읽어도 놓치지 않게 -c 뒤 피연산자는 모두 명령으로 보고, 위치 매개변수($0·$1·"$@")는 넘긴 값으로 채운 꼴도 본다"""
    # npx·npm exec 의 -c·--call 값은 셸 명령이다(래퍼를 걷어 내기 전에 본다)
    calls = [b for a, b in zip(words, words[1:]) if a in ("-c", "--call")] + [a.split("=", 1)[1] for a in words if a.startswith("--call=")] \
        if any(w.rsplit("/", 1)[-1] in ("npx", "npm", "pnpx") for w in words[:1]) else []
    cmd = unwrap(words)[0]
    name = cmd[0].rsplit("/", 1)[-1] if cmd else ""
    if calls:
        return calls
    if name in RUNNERS:
        # 러너 옵션(값 포함)을 다 알 수 없다: 하위 명령(run·exec) 뒤 인자의 앞 몇 자리부터를 각각 명령으로 본다
        k = 0 if not RUNNERS[name] else next((k for k, a in enumerate(cmd[1:8], 1) if a in RUNNERS[name]), None)
        tail = cmd[k + 1:] if k is not None else []
        return [shlex.join(tail[j:]) for j in range(min(len(tail), 6)) if tail[j] != "--"]
    if cmd and re.search(r"\s", cmd[0]):
        return [" ".join(cmd)]  # 명령 이름에 공백이 있으면 문자열 명령이다(sudo -s 'cat .env')
    if name == "busybox":
        return shell_scripts(cmd[1:])
    if name == "eval":
        return [" ".join(cmd[2:] if cmd[1:2] == ["--"] else cmd[1:])]
    if name == "trap":
        return [a for a in cmd[1:] if not a.startswith("-")][:1]
    if name == "watch":  # 인자를 이어 sh -c 로 돌린다
        i = 1
        while i < len(cmd) and cmd[i].startswith("-"):
            i += 1 + (cmd[i] in ("-n", "--interval", "-q", "--equexit"))
        return [" ".join(cmd[i:])]
    if name in ("su", "runuser", "flock", "script"):
        # -c 값(묶음 '-lc' 포함)은 셸 명령이다. runuser·flock 은 옵션 뒤 인자가 바로 실행할 명령일 수 있다(어디서 시작하는지 몰라 앞 몇 자리를 본다)
        out = []
        for k, a in enumerate(cmd[1:], 1):
            if a.startswith(("--command=", "--session-command=")):
                out.append(a.split("=", 1)[1])
            elif a in ("--command", "--session-command") or re.match(r"^-[a-zA-Z]*c", a) and not a.startswith("--"):
                out.append(("" if a.startswith("--") else a[a.index("c") + 1:]) or (cmd[k + 1] if k + 1 < len(cmd) else ""))
        if name in ("runuser", "flock"):
            rest = cmd[cmd.index("--") + 1:] if "--" in cmd else [a for a in cmd[1:] if not a.startswith("-")]
            out += [" ".join(rest[j:]) for j in range(min(len(rest), 4))]
        return out
    if name == "find":
        return [x for k, a in enumerate(cmd) if a in FIND_ACTIONS[1:] for x in shell_scripts(cmd[k + 1:])]
    if name not in SHELLS:
        return []
    inline, _, operands = shell_call(cmd)
    if not inline:
        return []
    script, params = (operands or [""])[0], operands[1:]
    return list(dict.fromkeys([fill_positional(script, params)] + operands))


def program(words):
    """래퍼를 걷어 낸 명령 이름(busybox sh 는 sh)"""
    cmd = unwrap(words)[0]
    name = cmd[0].rsplit("/", 1)[-1] if cmd else ""
    return cmd[1].rsplit("/", 1)[-1] if name == "busybox" and len(cmd) > 1 else name


def runs_input(words):
    """표준 입력을 명령으로 실행하는지: 셸(-c·스크립트 파일 없이, 또는 -s), source /dev/stdin"""
    cmd = unwrap(words)[0]
    cmd = cmd[1:] if cmd and cmd[0].rsplit("/", 1)[-1] == "busybox" else cmd
    name = program(cmd)
    if name in ("source", "."):
        return any(a in STDIN_PATHS for a in cmd[1:])
    if name not in SHELLS:
        return False
    inline, stdin, operands = shell_call(cmd)
    operands = [a for a in operands if not a.isdigit()]  # 'sh 0<<EOF' 의 0 은 fd 다(토큰으로는 '5 <' 와 구별되지 않아 여기서만 뺀다)
    return not inline and (stdin or not operands or operands[0] in STDIN_PATHS or bool(re.fullmatch(r"/(dev|proc/self)/fd/\d+", operands[0])))


def runs_shell(line):
    """명령 줄에 입력·문자열을 셸로 실행하는 명령이 있는지 — 그 줄의 heredoc 본문은 데이터가 아니다"""
    seg = []
    for t in tokenize(line) + [";"]:
        if t in SEPARATORS:
            words = split_redirects(seg)[0]
            if program(words) in SHELLS | {"source", "."} or shell_scripts(words):
                return True
            seg = []
        else:
            seg.append(t)
    return False


PRINTF_SIMPLE = re.compile(r"%[sd]")


def printed(cmd):
    """echo·printf 가 내는 글. 단순한 꼴(\\n·\\t 이스케이프, %s·%d·%% 형식)만 푼다 — 그 밖(\\x2e·\\056·%.0s·%b)은 None(모름)"""
    name, args = cmd[0].rsplit("/", 1)[-1], cmd[1:]
    if name == "echo":
        escapes = False
        while args and re.fullmatch(r"-[neE]+", args[0]):
            escapes = args[0][-1] == "e" if "e" in args[0] or "E" in args[0] else escapes
            args = args[1:]
        text = " ".join(args)
        if "\\" in text and not escapes:
            return None  # bash 의 echo 는 '\\n' 을 그대로 내고, 받는 셸·xargs 가 다르게 푼다('.e\\nv' → .env)
    else:
        fmt, rest, parts = (args or [""])[0], list(args[1:]), []
        if re.search(r"%(?![sd%])", fmt) or any("\\" in a for a in rest):
            return None  # %s 로 끼운 인자의 '\\n' 은 그대로 나가고 받는 셸·xargs 가 다르게 푼다
        while True:  # printf 는 인자가 남으면 형식을 되풀이한다(한 바퀴에 인자를 하나도 못 쓰면 멈춘다)
            before = len(rest)
            parts.append("%".join(PRINTF_SIMPLE.sub(lambda m: rest.pop(0) if rest else "", piece) for piece in fmt.split("%%")))
            if not rest or len(rest) == before:
                break
        text = "".join(parts + rest)
    if re.search(r"\\(?![nt])", text):
        return None
    return text.replace("\\n", "\n").replace("\\t", "\t")


def xargs_items(text):
    """xargs 가 나누는 항목(따옴표·역슬래시를 푼다). -I·-0·-d 처럼 줄·전체를 한 항목으로 보는 꼴도 같이 낸다(넓게 본다). 못 나누면 None"""
    try:
        words = shlex.split(text, posix=True)
    except ValueError:
        return None
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    return list(dict.fromkeys(words + lines + [text]))


SEARCH_VALUE_LETTERS = {"grep": "efmABCdD", "rg": "efgmrABCEMTjt", "ag": "pGmABC"}


def lists_files(name, args):
    """검색 명령이 파일 이름만 내는지(-l·-L·--files-with-matches, rg --files, ag -g). 값을 받는 글자 뒤의 l 은 그 값이다('-el')"""
    name = "grep" if name in ("egrep", "fgrep") else name
    flags = {"-l", "-L", "--files-with-matches", "--files-without-match", "--name-only"} | ({"--files"} if name == "rg" else set())
    for a in args:
        if a == "--":
            break
        if a.split("=", 1)[0] in flags:
            return True
        if re.fullmatch(r"-[a-zA-Z0-9]+", a):
            for c in a[1:]:
                if c in "lL" or name == "ag" and c == "g":
                    return True
                if c in SEARCH_VALUE_LETTERS.get(name, ""):
                    break
    return False


def roots_of(operands):
    """목록이 나오는 경로. 첫 피연산자가 패턴일 수 있어 경로가 하나뿐이면 현재 디렉터리도 본다"""
    return operands if len(operands) > 1 else operands + ["."]


def piped_list(cmd, piped_in):
    """xargs 가 받는 앞 명령의 출력(파일 목록) → ("items", 항목) | ("find", 명령) | ("names", .env 를 빼는지, 목록이 나오는 경로) | None(모름).
    파일 이름만 내는 검색(grep -l·rg -l·git grep -l)은 그 명령 자체가 막히지 않았으면 .env 를 읽지 않은 것이다(앞 명령은 먼저 검사한다).
    앞 명령도 파이프로 입력을 받으면 그 입력이 무엇인지 모른다"""
    name = cmd[0].rsplit("/", 1)[-1] if cmd else ""
    args = cmd[1:]
    operands = [a for a in args if not a.startswith("-")]
    short = [a for a in args if re.fullmatch(r"-[a-zA-Z0-9]+", a)]
    if name in ("echo", "printf"):
        text = printed(cmd)
        items = xargs_items(text) if text is not None else None
        return ("items", items) if items is not None else None
    if name == "find":
        return "find", cmd
    if name == "ls":  # -a·-A·-f(-a 를 켠다)는 .env 도 낸다
        hidden = any(long_opt(a.split("=", 1)[0], "--all", "--almost-all") for a in args) or any(re.search("[aAf]", a) for a in short)
        return "names", not hidden and not any(is_secret_env(o) for o in operands), operands or ["."]
    if name in ("fd", "fdfind"):  # 숨김·.gitignore 파일을 기본으로 뺀다. 첫 피연산자는 패턴, 그 뒤가 경로다
        hidden = any(long_opt(a.split("=", 1)[0], "--hidden", "--no-ignore", "--unrestricted") for a in args) or any(re.search("[HIu]", a) for a in short)
        valued = {"-e", "--extension", "-t", "--type", "-E", "--exclude", "-d", "--max-depth", "-S", "--size", "--changed-within", "--changed-before"}
        exts = [b for a, b in zip(args, args[1:]) if a in ("-e", "--extension")] + [a.split("=", 1)[1] for a in args if a.startswith("--extension=")]
        paths = [a for k, a in enumerate(args) if not a.startswith("-") and (k == 0 or args[k - 1] not in valued)][1:] or ["."]
        if exts and not any(sample.endswith("." + e.lstrip(".")) for e in exts for sample in PROTECTED_SAMPLES):
            paths = []  # 고른 확장자(-e py)는 보호 파일(lock·yaml·ts)이 아니다 → 쓰기 대상에 보호 파일이 없다
        return "names", not hidden, paths
    if name == "git":
        if "ls-files" in args:  # 추적 파일만 낸다. -o·-i 는 .gitignore 된 .env 도 낸다
            rest = args[args.index("ls-files") + 1:]
            hidden = any(long_opt(a.split("=", 1)[0], "--others", "--ignored") for a in rest) or any(re.search("[oi]", a) for a in rest if a in short)
            return "names", not hidden, [a for a in rest if not a.startswith("-")] or ["."]
        untracked = any(long_opt(a.split("=", 1)[0], "--no-index", "--untracked", "--no-exclude-standard", min_len=6) for a in args)
        if "grep" in args and not untracked and lists_files("grep", args[args.index("grep") + 1:]):
            return "names", True, roots_of([a for a in args[args.index("grep") + 1:] if not a.startswith("-")])
        if "diff" in args and not untracked and any(a in ("--name-only", "--name-status") for a in args):
            ops = [a for a in args[args.index("diff") + 1:] if not a.startswith("-")]  # '--' 뒤 경로도 저장소 밖이면 no-index 다
            if any(any(os.path.exists(x) for x in absolutes(a)) and not resolve(a) for a in ops):
                return None  # 경로가 작업 트리 밖이면 git 이 --no-index 로 돌아 .gitignore 된 .env 도 낸다
            return "names", True, args[args.index("--") + 1:] if "--" in args else ["."]
        return None
    if name in ("grep", "egrep", "fgrep", "rg", "ag") and not piped_in and lists_files(name, args):
        return "names", True, roots_of(operands)
    return None


def list_verdict(feed, consumer, replace, group):
    """파일 목록(feed)을 인자로 받는 명령(consumer) → (막을 판정 또는 None, 바로 뒤에서 볼 만든 세그먼트)"""
    prog = consumer[0].rsplit("/", 1)[-1] if consumer else ""
    args = consumer[1:]
    runs = program(consumer) in SHELLS or prog in ("eval", "source", ".")  # 받은 값을 명령으로 쓸 수 있다
    consumes = runs or prog in READERS | COPIERS and not non_reader(consumer)
    edits = runs or prog in COPIERS or prog in REMOVERS or prog in ("tee", "truncate", "touch") or (
        prog in ("sed", "perl") and any(a.startswith("--in-place") or re.match(r"^-[a-zA-Z]*i", a) for a in args))
    made = None
    if feed and feed[0] == "items":
        made = [[a.replace(replace, item) for a in consumer] for item in feed[1]] if replace else [consumer + feed[1]]
    elif feed and feed[0] == "find":
        made = [m] if (m := find_feeding(feed[1], consumer, replace)) else None
    if made is not None:
        return None, made_segments(made, group)
    if feed and feed[0] == "names":
        if consumes and not feed[1]:
            return "secret-read", []
        kind = next((k for r in feed[2] for k in [overlaps_protected(r, inside=True) or protected(r)
                                                  or ("lock" if not names_miss([(r.rstrip("/").rsplit("/", 1)[-1], False)], PROTECTED_SAMPLES) else None)] if k), None)
        return ("protected:" + kind if edits and kind else None), []
    return ("piped-list" if consumes or edits else None), []


def sets_rg_config(segs):
    """rg 설정 파일 경로(RIPGREP_CONFIG_PATH)를 정할 수 있는지. 읽기·검색 명령(rg -n RIPGREP_CONFIG_PATH)에서는 명령 이름 앞(대입)만,
    그 밖의 명령(export·declare -n·read·printf -v·set -a 뒤 대입 등)에서는 이름이 단어로 나오기만 해도 정한다고 본다"""
    for _, seg, _ in segs:
        words = split_redirects(seg)[0]
        cmd = unwrap(words)[0]
        prog = cmd[0].rsplit("/", 1)[-1] if cmd else ""
        # 읽기 명령에서도 대입 꼴(VAR=…)은 낱말 어디에 있든 본다(env -S 'RIPGREP_CONFIG_PATH=x rg …' 는 한 낱말 안에 있다)
        if any(re.search(r"(?<![A-Za-z0-9_])RIPGREP_CONFIG_PATH\+?=", t) for t in words) or any(
                re.search(r"(?<![A-Za-z0-9_])RIPGREP_CONFIG_PATH(?![A-Za-z0-9_])", t)
                for t in (words[:len(words) - len(cmd)] if prog in READERS else words)):
            return True
    return False


def find_feeding(find, consumer, replace):
    """'find … | xargs cmd' → 'find … -exec cmd {} +'(같은 파일을 넘긴다). 목록 꼴을 바꾸는 동작(-printf·-ls·-exec 등)이 있으면 None"""
    args = find[1:]
    if any(a in FIND_ACTIONS or a in ("-printf", "-fprint", "-fprint0", "-fprintf", "-ls", "-fls") for a in args):
        return None
    run = ["-exec"] + ([a.replace(replace, "{}") for a in consumer] + [";"] if replace else consumer + ["{}", "+"])
    if any(a in ("-print", "-print0") for a in args):
        return find[:1] + [x for a in args for x in (run if a in ("-print", "-print0") else [a])]
    start = next((k for k, a in enumerate(args) if a not in ("-L", "-H", "-P")), len(args))
    split = next((k for k in range(start, len(args)) if args[k][:1] in "-(!,"), len(args))
    if any(a in ("-o", "-or", ",") for a in args[split:]):  # 기본 -print 는 식 전체에 붙는다
        return find[:1] + args[:split] + ["("] + args[split:] + [")"] + run
    return find + run


def braces(word):
    """중괄호 확장(.env{,.local} → .env, .env.local). 안쪽부터 펼친다"""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    return [w for part in m.group(1).split(",") for w in braces(word[:m.start()] + part + word[m.end():])][:64]


def expand(path):
    """셸이 펼칠 중괄호·glob 이면 실제로 맞는 파일 이름까지(내용은 읽지 않는다). bash 의 [^..] 는 [!..] 와 같다"""
    out = []
    for word in braces(path):
        word = word.replace("[^", "[!")
        out.append(word)
        if GLOB_CHARS.search(word):
            out += [m for b in sorted(bases) for m in sorted(glob.glob(os.path.join(b, os.path.expanduser(word))))]  # 셸처럼 이름 순
    return out


def absolutes(path):
    """기준 디렉터리 후보마다의 절대 경로"""
    return {os.path.normpath(os.path.join(b, os.path.expanduser(path))) for b in bases}


def secret_name(name):
    if name in (".env.example", ".env.sample", ".env.template"):
        return False
    return name == ".env" or name.startswith(".env.")


def is_secret_env(path):
    for p in expand(path):
        name = p.rstrip("/").rsplit("/", 1)[-1]
        if secret_name(name):
            return True
        # 아직 없는 파일도 막는다: 점으로 시작하는 패턴(.env*, .en?, .en[v])이 .env 류와 맞으면
        if GLOB_CHARS.search(name) and name.startswith(".") and any(fnmatch.fnmatchcase(n, name) for n in (".env", ".env.local")):
            return True
    return False


def resolve(path):
    """기준 디렉터리 후보마다의 저장소 상대 경로(저장소 밖은 뺀다)"""
    if not TOP:
        return []
    rels = (os.path.relpath(a, TOP) for a in absolutes(path))
    return [r for r in rels if r != ".." and not r.startswith("../")]


def unwrap(seg):
    """앞의 VAR=val·셸 키워드·래퍼(옵션·옵션 값·필수 인자 포함)를 걷어 내고
    (실제 명령, 래퍼가 바꾼 작업 디렉터리 목록, xargs 옵션 {replace: -I 문자열, argfile: -a 여부} 또는 None)을 돌려준다"""
    chdirs, xargs = [], None
    while seg:
        while len(seg) > 1 and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]  # 마지막 낱말은 남긴다: 'sudo -s "A=1 cat .env"' 의 문자열은 대입이 아니라 명령이다
        if seg and seg[0] in KEYWORDS:
            seg = seg[1:]
            continue
        name = seg[0].rsplit("/", 1)[-1] if seg else ""
        if name not in WRAPPERS:
            return seg, chdirs, xargs
        shorts, longs, positional = WRAPPERS[name]
        if name == "xargs":
            xargs = {"replace": None, "argfile": False}
        i, split = 1, None
        while i < len(seg) and seg[i].startswith("-") and seg[i] != "-":
            opt = seg[i]; i += 1
            if opt == "--":
                break
            if opt.startswith("--"):
                key, _, value = opt.partition("=")
                takes = key in longs and not value
            else:  # 묶인 짧은 옵션('-Eu root'): 값을 받는 옵션이 맨 끝일 때만 다음 토큰이 값
                key = "-" + next((c for c in opt[1:] if c in shorts), "")
                value = opt[opt.index(key[1]) + 1:] if key != "-" else ""
                takes = key != "-" and not value
            if takes and i < len(seg):
                value = seg[i]; i += 1
            if name == "xargs":
                if key == "-I" or long_opt(key, "--replace"):
                    xargs["replace"] = value or "{}"
                elif key == "-" and "i" in opt[1:]:  # -i[문자열](옛 -I)
                    xargs["replace"] = opt[opt.index("i") + 1:] or "{}"
                xargs["argfile"] |= key == "-a" or long_opt(key, "--arg-file")
            if name == "env" and key in ("-S", "--split-string"):
                split = value  # env -S 'cat .env' — 문자열이 곧 명령이다
            if (name, key) in (("env", "-C"), ("env", "--chdir"), ("sudo", "-D"), ("sudo", "--chdir")) and value:
                chdirs.append(value)  # env -C DIR rm x — 안쪽 명령의 상대 경로는 DIR 기준이다
        seg = seg[i + positional:]
        if split is not None:
            seg = [t.translate(UNLITERAL) for t in tokenize(split)] + seg
    return seg, chdirs, xargs


def overlaps_protected(path, inside=False, parents=True, lock_parents=None):
    """path 가 보호 디렉터리 자체이거나 그 상위(저장소 바깥 상위 포함)면 종류를 돌려준다. inside 면 그 안쪽 경로도, parents=False 면 상위는 빼고.
    lock 은 파일이라 상위를 따로 정한다(lock_parents, 기본은 parents) — 'find backend -name *.pyc -exec rm -r' 는 uv.lock 에 닿지 않는다"""
    if not TOP:
        return None
    for full in absolutes(path):
        for tree, kind in PROTECTED_TREES.items():
            up = parents if kind != "lock" or lock_parents is None else lock_parents
            tree = os.path.join(TOP, tree)
            if full == tree or (up and tree.startswith(full.rstrip("/") + "/")) or (inside and full.startswith(tree + "/")):
                return kind
    return None


def copy_overwrites_lock(src, copied, deletes=False):
    """디렉터리째 복사(cp -r·rsync)한 목적지가 lock 파일의 상위면, 원본에 같은 상대 경로의 파일이 있을 때(원본을 모르면 늘) 덮어쓴다.
    glob 이 남은 원본('/tmp/e/b*')은 모르는 원본으로, glob 이 든 목적지는 glob 앞 디렉터리로 본다.
    deletes(rsync --delete 류)면 원본에 없는 목적지 파일을 지우므로 원본과 상관없이 lock 의 상위면 막는다"""
    if not TOP:
        return False
    srcs = [x for x in expand(src)]
    known = not any(GLOB_CHARS.search(x) for x in srcs)
    sources = [a for x in srcs for a in absolutes(x) if os.path.lexists(a)] if known else []
    targets = []
    for c in expand(copied):
        m = GLOB_CHARS.search(c)
        targets += absolutes(c[:m.start()].rsplit("/", 1)[0] or "." if m else c)
        known = known and not m
    for target in targets:
        for tree, kind in PROTECTED_TREES.items():
            lock = os.path.join(TOP, tree)
            if kind == "lock" and (lock == target or lock.startswith(target.rstrip("/") + "/")):
                rel = os.path.relpath(lock, target)
                if deletes or not known or not sources or any(os.path.lexists(os.path.join(s, rel)) for s in sources):
                    return True
    return False


def protected(path):
    """원래 문자열과 저장소 기준 경로(cwd·cd 반영) 둘 다 본다 — 'cd backend && echo x > uv.lock'"""
    return protected_kind(path) or next((k for r in resolve(path) for k in [protected_kind(r)] if k), None)


def protected_kind(path):
    p = path.replace("\\", "/")
    if p.rstrip("/").rsplit("/", 1)[-1] in LOCK_FILES:
        return "lock"  # 이름으로 본다 — cd 를 거친 상대 경로일 수 있다
    # 경로 조각을 glob 으로 맞춰 본다 — 아직 없는 파일을 가리키는 패턴(gen*/schema.d.ts)도 잡는다
    parts, tree = [x for x in p.split("/") if x not in ("", ".")], GENERATED_DIR.split("/")
    for start in range(len(parts) - len(tree) + 1):
        if all(fnmatch.fnmatchcase(t, w) for t, w in zip(tree, parts[start:])):
            return "generated"
    return None


class Seg(list):
    """펼친 세그먼트(변수·치환 값을 넣은 꼴). origin 은 같은 명령을 여러 값으로 펼쳤을 때 그 명령 앞 세그먼트(파이프 입력을 찾을 때)"""
    def __init__(self, words, origin=None, alt=False):
        super().__init__(words)
        self.origin, self.alt = origin, alt


VARS = {}  # 명령 안에서 정한 변수 → 가능한 값들(조건부로 정하면 여럿)
ALIASES = {}  # 명령 안에서 정한 별칭 → 값
WRITTEN = {}  # 명령이 쓰는 파일(절대 경로) → 쓴 내용(모르면 None)
EXPANDED_SCRIPTS = set()  # 이미 펼친 스크립트(절대 경로 묶음)
INLINED = {}  # 함수·별칭을 펼친 횟수(재귀 함수가 끝없이 펼쳐지지 않게)
DECLARERS = ("export", "declare", "typeset", "local", "readonly")
# 인라인 코드(-c·-e·heredoc·here-string)로 파일을 읽을 수 있는 인터프리터 — 코드에 .env 류 경로가 보이면 막는다
CODE_RUNNERS = re.compile(r"python[0-9.]*|pypy3?|node|nodejs|deno|bun|perl|ruby|php|lua|luajit|Rscript|osascript|pwsh|powershell|g?awk|mawk|nawk")
SECRET_MENTION = re.compile(r"(?:^|(?<=[\s'\"(,=<:\[{]))([^\s'\"(),;<>|&`\[\]{}]*\.env[^\s'\"(),;<>|&`]*)")
DOTENV_LOADERS = re.compile(r"load_dotenv|dotenv_values|dotenv/config|require\(\s*['\"]dotenv['\"]\s*\)|from\s+['\"]dotenv['\"]|import\s+['\"]dotenv")
SSH_TAKES = "BbcDEeFIiJLlmOoPpQRSWw"  # ssh 의 값을 받는 짧은 옵션
PARALLEL_SOURCES = (":::", "::::", ":::+", "::::+")
VAR_REF = re.compile(r"__SUBST(\d+)__|\$\{([^{}]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")


def mentions_secret(text):
    """인라인 코드가 .env 류 경로를 적거나 dotenv 로 불러오는지(.env.example 은 아니다). 문자열을 이어 붙여 만든 경로는 못 본다"""
    return bool(DOTENV_LOADERS.search(text)) or any(is_secret_env(c.rstrip(".,;:")) for c in SECRET_MENTION.findall(text))


def fill_positional(script, params):
    """위치 매개변수($0·$1·${2}·"$@"·$*)를 넘긴 값으로 채운다(params[0] 이 $0)"""
    return re.sub(r"\$\{?([0-9@*])\}?", lambda m: " ".join(params[1:]) if m.group(1) in "@*"
                  else params[int(m.group(1))] if int(m.group(1)) < len(params) else "", script)


def define_functions(text):
    """'name() { … }'·'function name { … }' 의 본문을 기록한다 — 부르는 곳에서 인자를 채워 명령으로 본다"""
    for m in re.finditer(r"(?:\bfunction\s+([A-Za-z_][\w:.-]*)\s*(?:\(\s*\))?|(?<![\w$.-])([A-Za-z_][\w:.-]*)\s*\(\s*\))\s*([{(])", text):
        start = text.rfind("\n", 0, m.start()) + 1  # 따옴표·주석 판정은 그 줄 안에서(긴 스크립트에서 매번 처음부터 훑지 않게)
        if quoted_at(text[start:m.end()], m.start() - start) or in_comment(text[start:m.end()], m.start() - start):
            continue
        opener, closer = m.group(3), "}" if m.group(3) == "{" else ")"
        depth, j, quote = 1, m.end(), None
        while j < len(text) and depth:
            c = text[j]
            if quote:
                j += c == "\\" and quote == '"'
                quote = None if c == quote else quote
            elif c == "\\":
                j += 1
            elif c in "'\"":
                quote = c
            else:
                depth += (c == opener) - (c == closer)
            j += 1
        FUNCS.setdefault(m.group(1) or m.group(2), []).append(text[m.end():j - 1])


def heredoc_input(raw):
    """세그먼트가 표준 입력으로 받는 heredoc 본문·here-string"""
    out = []
    for k, t in enumerate(raw[:-1]):
        m = re.fullmatch(r"-?__HEREDOC(\d+)__", raw[k + 1]) if t == "<<" else None
        if m:
            out.append("\n".join(HEREDOCS[int(m.group(1))]) + "\n")
        elif t == "<<<":
            out.append(raw[k + 1].translate(UNLITERAL) + "\n")
    return out


def tracked(word):
    """저장소에 커밋된(추적하는) 파일인지 — 리뷰를 거친 스크립트라 내용까지 보지 않는다"""
    paths = [a for a in absolutes(word) if TOP and a.startswith(TOP + "/")]
    if not paths or len(paths) != len(absolutes(word)):
        return False
    try:
        return all(subprocess.run(["git", "-C", TOP, "ls-files", "--error-unmatch", "--", os.path.relpath(a, TOP)],
                                  capture_output=True).returncode == 0 for a in paths)
    except OSError:
        return False


TEMP_DIRS = tuple({os.path.realpath(d) for d in ("/tmp", "/var/tmp", os.environ.get("TMPDIR") or "/tmp")})


def authored(path):
    """에이전트가 만들었을 수 있는 스크립트 위치인지: 저장소 안, 임시 디렉터리, 홈(점 디렉터리·점 파일 밖).
    설치된 프로그램(/usr/bin/xzgrep)·셸 설정(~/.bashrc, ~/.nvm)은 보지 않는다"""
    real = os.path.realpath(path)
    home = os.path.realpath(os.path.expanduser("~"))
    if TOP and (real + "/").startswith(TOP + "/") or any((real + "/").startswith(d.rstrip("/") + "/") for d in TEMP_DIRS):
        return True
    return real.startswith(home + "/") and not any(part.startswith(".") for part in os.path.relpath(real, home).split("/"))


def read_text(path, limit=1_000_000):
    """디스크의 파일 내용(.env 류는 읽지 않는다). 없거나 너무 크면 None"""
    if is_secret_env(path) or not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return None


def file_text(word):
    """셸이 읽을 파일의 내용: 이 명령이 쓴 파일은 쓴 내용, 프로세스 치환 <(…) 은 그 출력. 모르거나(없는 파일 포함) .env 류면 None"""
    if word == "/dev/null":
        return ""
    m = re.fullmatch(r"__SUBST(\d+)__", word)
    if m:
        opener, body = SUBSTS[int(m.group(1))]
        return subst_output(body) if opener == "<(" else None
    if "__SUBST" in word or "$" in word or is_secret_env(word):
        return None
    texts = {}
    for path in [p for p in expand(word) if not GLOB_CHARS.search(p)]:
        for a in absolutes(path):
            text = WRITTEN[a] if a in WRITTEN else read_text(a)
            if text is None:
                return None
            texts.setdefault(a, text)
    if not texts:
        return None
    # glob·중괄호로 고른 파일 여럿은 cat 처럼 사이에 아무것도 넣지 않고 잇는다. glob 순서는 셸 로캘에 따라 다르다
    # (C 는 코드 순, en_US 등은 대소문자를 거의 무시) — 두 순서가 다르면 둘 다 본다(줄을 바꿔 이어 둔다)
    joined = "".join(texts.values())
    other = "".join(texts[a] for a in sorted(texts, key=lambda a: (a.casefold(), a))) if GLOB_CHARS.search(word) else joined
    return joined if other == joined else joined + "\n" + other


def command_output(cmd, stdin=None, reads=()):
    """명령이 내는 글 — 아는 꼴만 푼다(echo·printf, cat 파일·입력, $(< 파일), dirname·basename). 모르면 None"""
    if not cmd:
        return file_text(reads[-1]) if reads else None
    name, args = cmd[0].rsplit("/", 1)[-1], cmd[1:]
    if name in ("echo", "printf"):
        text = printed(cmd)
        return None if text is None else text + ("\n" if name == "echo" else "")
    if name == "cat" and not any(a.startswith("-") and a != "-" for a in args):
        parts = [stdin if a == "-" else file_text(a) for a in args or ["-"]]
        return None if any(p is None for p in parts) else "".join(parts)
    if name in ("dirname", "basename") and len(args) == 1 and not args[0].startswith("-"):
        path = args[0].rstrip("/") or "/"
        return (os.path.dirname(path) or ".") if name == "dirname" else os.path.basename(path)
    return None


def stdin_of(raw, reads, producer_text=None):
    """세그먼트의 표준 입력 내용(heredoc·here-string, '< 파일', 파이프로 받은 앞 명령의 출력). 모르면 None"""
    docs = heredoc_input(raw)
    if docs:
        return "".join(docs)
    if reads:
        return file_text(reads[-1])
    return producer_text


def subst_output(body):
    """명령 치환·프로세스 치환 안 명령의 출력(명령 하나이고 아는 꼴일 때만). 모르면 None"""
    if "\n" in body.strip() or "<<" in body.replace("<<<", ""):
        return None
    tokens = tokenize(body)
    if any(t in SEPARATORS for t in tokens):
        return None
    words, reads, _ = split_redirects(tokens)
    return command_output(unwrap(words)[0], stdin_of(tokens, reads), reads)


def var_values(name):
    if name in VARS:
        return VARS[name]
    if name == "HOME":
        return [os.path.expanduser("~")]
    if name == "PWD":
        return sorted(bases)
    return None


def param_values(expr):
    """${…} 의 가능한 값. 기본값(${a:-x})은 명령 밖에서 정한 값을 모르니 기본값 쪽을 본다. 모르면 None"""
    if expr.startswith("#") and len(expr) > 1:
        vals = var_values(expr[1:])
        return None if vals is None else [None if v is None else str(len(v)) for v in vals]
    m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^\]]*\])?(.*)", expr, re.S)
    if not m:
        return None
    vals, op = var_values(m.group(1)), m.group(3)
    if not op:
        return vals
    d = re.fullmatch(r"(:?)([-=?+])(.*)", op, re.S)
    if d:
        alt = word_variants(d.group(3))
        if d.group(2) == "+":
            return alt + [""]
        return alt if vals is None else [v for v in vals if v] + (alt if "" in vals or None in vals or not d.group(1) else [])
    if vals is None:
        return None
    out = [None if v is None else transform(v, op) for v in vals]
    return out if any(v is not None for v in out) else None


def transform(v, op):
    """값을 바꾸는 확장(#·##·%·%%·/·//·:off:len·^^·,,). 모르는 꼴이면 None"""
    m = re.fullmatch(r"(##|#|%%|%)(.*)", op, re.S)
    if m:
        kind, pat = m.group(1), (word_variants(m.group(2)) or [""])[0]
        for k in (range(len(v) + 1) if kind in ("#", "%%") else range(len(v), -1, -1)):
            if kind[0] == "#" and fnmatch.fnmatchcase(v[:k], pat):
                return v[k:]
            if kind[0] == "%" and fnmatch.fnmatchcase(v[k:], pat):
                return v[:k]
        return v
    m = re.fullmatch(r"/([/#%]?)([^/]*)(?:/(.*))?", op, re.S)
    if m:
        mode, pat, rep = m.group(1), (word_variants(m.group(2)) or [""])[0], (word_variants(m.group(3) or "") or [""])[0]
        if not pat:
            return v
        rx = fnmatch.translate(pat)
        rx = ("^" if mode == "#" else "") + re.sub(r"\\[Zz]$", "", rx) + ("$" if mode == "%" else "")  # 끝 고정(3.14 부터 \z) 은 뗀다
        return re.sub(rx, lambda _: rep, v, count=0 if mode == "/" else 1)
    m = re.fullmatch(r":\s*(-?\d+)\s*(?::\s*(-?\d+)\s*)?", op)
    if m:
        off = int(m.group(1))
        off = max(len(v) + off, 0) if off < 0 else off
        if m.group(2) is None:
            return v[off:]
        n = int(m.group(2))
        return v[off:off + n] if n >= 0 else v[off:len(v) + n]
    cases = {"^^": v.upper(), ",,": v.lower(), "^": v[:1].upper() + v[1:], ",": v[:1].lower() + v[1:], "~~": v.swapcase(), "~": v.swapcase()}
    return cases.get(op)


def word_variants(t, limit=16):
    """낱말의 변수·명령 치환 중 값을 아는 것을 펼친 꼴들(최대 limit 개). 모르는 것은 그대로 둔다"""
    out = []

    def go(prefix, rest):
        if len(out) >= limit:
            return
        m = VAR_REF.search(rest)
        if not m:
            out.append(prefix + rest)
            return
        if m.group(1) is not None:
            opener, body = SUBSTS[int(m.group(1))]
            text = subst_output(body) if opener in ("$(", "`") else None
            # 출력을 모르는 치환이 .env·보호 경로에 붙어 있으면(cat .env$(true)) 빈 출력 꼴도 본다
            bare = re.sub(r"__SUBST\d+__", "", t)
            vals = [text.rstrip("\n")] if text is not None else [None, ""] if bare and (is_secret_env(bare) or protected(bare)) else None
        elif m.group(2) is not None:
            vals = param_values(m.group(2))
        else:
            vals = var_values(m.group(3))
        if vals is None:
            go(prefix + rest[:m.end()], rest[m.end():])
            return
        for v in list(dict.fromkeys(vals))[:limit]:
            if v is None:  # 모르는 값은 그대로 둔다
                go(prefix + rest[:m.end()], rest[m.end():])
            else:
                go(prefix + rest[:m.start()] + v.translate(PROTECT), rest[m.end():])
    go("", t)
    return out


def over_budget():
    """펼치기(변수·스크립트·함수)에 쓴 시간이 5초를 넘었는지 — 넘으면 더 펼치지 않는다(10초 alarm 으로 막히지 않게, 한계)"""
    return time.monotonic() - STARTED > 5


def segment_variants(seg, limit=16):
    """세그먼트 낱말마다 펼친 꼴의 곱(최대 limit 개). 펼친 값에 공백·줄바꿈이 있으면 낱말을 나눈 꼴(따옴표 없는 확장)도 본다"""
    if over_budget():
        return [list(seg)]
    per = []
    for t in seg:
        opts = []
        for v in word_variants(t):
            opts.append([v])
            pieces = [x for x in re.split(r"[\s\ue00a]+", v) if x]
            if v != t and len(pieces) > 1 and VAR_REF.fullmatch(t):
                opts.append(pieces)
        per.append(opts)
    out = []
    for combo in itertools.product(*per):
        out.append([w for part in combo for w in part])
        if len(out) >= limit:
            break
    return out


def set_var(name, values, union):
    """조건부로 정하면 앞 값(정한 적 없으면 None — 명령 밖 값이라 펼치지 않는다)도 가능한 값으로 남긴다"""
    VARS[name] = list(dict.fromkeys((VARS.get(name, [None]) if union else []) + list(values)))[:16]


def record_vars(words, raw, following, union):
    """변수·별칭을 정하는 명령(a=1, export a=1, for a in …, read a <<< …, printf -v a …, alias x=…)을 기록한다.
    조건부(if 안, && · || 앞뒤)로 정하면 앞 값과 함께 둘 다 가능한 값으로 둔다"""
    w = list(words)
    while w and w[0] in KEYWORDS:
        w = w[1:]
    if not w:
        return
    if all(re.match(r"[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=", x) for x in w):
        for x in w:
            key, _, value = x.partition("=")
            name = re.sub(r"\[.*|\+$", "", key)
            if value == "" and following is not None and len(w) == 1 and following[0] == "(":
                set_var(name, split_redirects(following[1])[0] or [""], union)  # 배열 a=(x y)
                continue
            set_var(name, [None if old is None else old + value for old in VARS.get(name, [None])] if key.endswith("+") else [value], union or "[" in key)
        return
    name = w[0].rsplit("/", 1)[-1]
    if name in DECLARERS:
        for x in w[1:]:
            m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^\]]*\])?(\+?)=(.*)", x, re.S)
            if m:
                set_var(m.group(1), [m.group(4)], union)
    elif name in ("for", "select") and len(w) > 2 and w[2] == "in":
        set_var(w[1], w[3:] or [""], False)
    elif name == "alias":
        for x in w[1:]:
            if "=" in x and not x.startswith("-"):
                key, _, value = x.partition("=")
                ALIASES[key] = value
    elif name in ("read", "mapfile", "readarray"):
        names, k = [], 1
        takes = "adinNptu" if name == "read" else "dnOsuCc"  # 값을 받는 옵션
        while k < len(w):
            x = w[k]; k += 1
            if x.startswith("-") and len(x) > 1:
                k += x[-1] in takes
            else:
                names.append(x)
        given = [x.rstrip("\n") for x in heredoc_input(raw)]
        if names and given:
            set_var(names[0], given + [p for g in given for p in g.split("\n")], union)
    elif name == "printf" and len(w) > 2 and w[1] == "-v":
        text = printed(["printf"] + w[3:])
        if text is not None:
            set_var(w[2], [text], union)


def script_text(word, direct=False):
    """셸이 실행할 스크립트 파일의 내용 → 글, '' (살펴볼 것 없음: 커밋된 파일·셸 스크립트가 아닌 실행 파일·값을 모르는 경로) 또는 None(내용을 모름)"""
    whole = re.fullmatch(r"__SUBST(\d+)__", word)
    if "$" in word or "__SUBST" in word and not whole or whole and SUBSTS[int(whole.group(1))][0] != "<(":
        return ""  # 명령 밖·명령 출력으로 정한 경로는 알 수 없다(한계)
    if whole:  # 프로세스 치환 <(…): 출력을 아는 꼴(echo·printf·cat)만 본다. 모르면(source <(kubectl completion bash)) 보지 않는다 — 한계
        return file_text(word) or ""
    written = any(a in WRITTEN for a in absolutes(word))
    if not written and (not word or over_budget() or not all(authored(a) for a in absolutes(word)) or tracked(word)
                        or not any(os.path.isfile(a) for p in expand(word) for a in absolutes(p))):
        return ""  # 커밋된 파일, 없는 파일·디렉터리(실행되지 않는다. 이 명령이 모르는 방법으로 만들면 못 본다 — 한계)
    if direct and not written:
        head = b""
        for a in absolutes(word):
            try:
                with open(a, "rb") as fh:
                    head = fh.read(4096)
                break
            except OSError:
                continue
        if b"\0" in head or head.startswith(b"\x7fELF"):
            return ""  # 실행 파일(바이너리)
    text = file_text(word)
    if text is None:
        return None
    if direct and not text.startswith("#!") and not re.fullmatch(r"[^.]*|.*\.(sh|bash|zsh|ksh)", word.rsplit("/", 1)[-1]):
        return ""  # shebang 없는 셸 스크립트로 보지 않는 확장자(.py 등)
    if direct and text.startswith("#!"):
        parts = text.split("\n", 1)[0][2:].split()
        interp = parts[0].rsplit("/", 1)[-1] if parts else ""
        if interp == "env":
            interp = next((p for p in parts[1:] if not p.startswith("-") and "=" not in p), "")
        if interp not in SHELLS:
            return ""  # 다른 인터프리터의 스크립트(python·node)는 보지 않는다(한계)
    return text


def fd_variants(ops, raw):
    """셸 피연산자의 두 가지 읽기: 그대로, 리다이렉트 바로 앞 숫자(sh 0<<EOF 의 0)를 fd 로 보고 그 자리만 뺀 꼴.
    토큰으로는 '0<<' 와 '0 <<'(인자 0)가 구별되지 않아 둘 다 본다. 리다이렉트 앞 숫자가 없으면 그대로 하나"""
    flags, i = [], 0  # split_redirects 가 남기는 단어마다 fd 숫자인지
    while i < len(raw):
        if raw[i] in REDIRECTS or raw[i] == "<<":
            i += 2
            continue
        flags.append(raw[i].isdigit() and i + 1 < len(raw) and (raw[i + 1] in REDIRECTS or raw[i + 1] == "<<")); i += 1
    flags = flags[len(flags) - len(ops):] if 0 < len(ops) <= len(flags) else []  # 피연산자는 단어의 끝부분이다
    dropped = [a for a, fd in zip(ops, flags) if not fd] if flags else list(ops)
    return [ops] if dropped == ops else [ops, dropped]


def opens_function(index):
    """segments[index] 가 함수 정의 본문을 여는지 — 'f() {'·'function f {'·'function f() {'·'f() ( … )'·'function f ( … )',
    이름·괄호와 본문 사이 줄바꿈도"""
    sep, seg, group = segments[index]
    if not isinstance(seg, list):
        return False
    if seg[:1] == ["function"] and seg[2:3] == ["{"]:
        return True
    def back(k):  # 같은 묶음에서 k 앞의 세그먼트 번호(빈 줄은 건너뛴다). 없으면 None
        k -= 1
        while k >= 0 and segments[k][2] == group and segments[k][0] == "\n" and segments[k][1] == []:
            k -= 1
        return k if k >= 0 and segments[k][2] == group and isinstance(segments[k][1], list) else None
    def named(k):  # 'f' 또는 'function f'
        return k is not None and (len(segments[k][1]) == 1 or segments[k][1][:1] == ["function"] and len(segments[k][1]) == 2)
    def empty_parens(k):  # k 가 'f()' 의 ')' 이면 이름 쪽 번호
        if k is None or segments[k][:2] != (")", []):
            return None
        k = back(k)
        return back(k) if k is not None and segments[k][:2] == ("(", []) else None
    if seg[:1] == ["{"] and sep == ")":  # 'f() {' — 이 세그먼트의 ')' 가 'f()' 의 닫는 괄호
        k = back(index)
        return k is not None and segments[k][:2] == ("(", []) and named(back(k))
    if seg[:1] == ["{"] and sep == "\n" or sep == "(":  # 'f()⏎{'·'function f⏎{'·'f() ( … )'·'function f ( … )'
        k = back(index)
        return named(empty_parens(k)) or k is not None and segments[k][1][:1] == ["function"] and len(segments[k][1]) == 2
    return False


block, ask = None, False
segments = commands(os.environ["CMD"])
# rg 는 설정 파일(RIPGREP_CONFIG_PATH)로도 옵션(--hidden 등)을 받는다. 앞에 붙이든 export·declare 로 내보내든 명령 어디서 정하면 rg 를 막는다
rg_config = sets_rg_config(segments)
RESTORE = object()  # 끼워 넣은 명령(파이프로 받은 셸 입력 등)이 끝나면 바깥 작업 디렉터리를 되돌리는 표시(구분자 자리라 입력으로 만들 수 없다)
restores = []
made_count = 0  # 파이프 입력으로 만들어 끼운 명령 수
current, previous, saved, pushed, seen, conditional = {cwd}, {cwd}, [], [], {cwd}, 0
# frames: 서브셸 '(' 마다 (들어갈 때의 변수, 함수 본문인지, 들어갈 때의 조건 깊이) — 깊이가 같은 ')' 에서만 닫고 변수를 되돌린다
# (서브셸 안 대입은 밖에 남지 않는다. case 패턴의 'a)' 는 case 안이라 깊이가 달라 닫지 않는다).
# groups_open: '{' 마다 함수 본문인지. 함수 본문(정의만 하고 부르지 않을 수 있다) 안의 쓰기·대입·cd 는 조건부로 본다.
# outer_maybe: 지금 묶음(명령 치환·끼운 명령)이 조건부 자리에서 나왔는지
frames, groups_open, outer_maybe, maybe_run = [], [], False, False
for index, (sep, seg, group) in enumerate(segments):
    if PRE_BLOCKS:
        block = PRE_BLOCKS[0]; break
    if sep is RESTORE:
        # 파이프 안의 셸은 하위 프로세스다 — 그 안의 cd 는 바깥에 남지 않는다
        current, previous, saved, pushed, conditional, frames, groups_open, outer_maybe = restores[seg["state"]]
        continue
    if group and group != segments[index - 1][2]:
        # 명령 치환은 바깥 명령이 다 나온 뒤에 이어진다. 어느 시점에 도는지 몰라 거쳐 간 디렉터리 전부에서 시작해 안의 cd 를 따라간다
        # 조건부 자리에서 나온 치환(f() { : $(…); })·끼운 명령은 그 안도 조건부다
        outer_maybe = maybe_run or GROUP_TEXT.get(group) in MAYBE_BODIES
        current, previous, saved, pushed, conditional, frames, groups_open = set(seen), set(seen), [], [], 0, [], []
    alt = getattr(seg, "alt", False)  # 같은 명령을 다른 값으로 펼친 꼴 — 괄호·키워드는 원래 꼴에서 이미 셌다
    function_body = not alt and opens_function(index)
    if alt:
        pass
    elif sep == "(":
        saved.append(current)
        frames.append(({k: list(v) for k, v in VARS.items()}, function_body, conditional))
    elif sep == ")" and saved and frames and frames[-1][2] == conditional:  # 짝이 맞는 ')' 만 서브셸 끝이다
        current = saved.pop()  # 서브셸 안의 cd 는 밖에 남지 않는다
        outer_vars = frames.pop()[0]
        VARS.clear(); VARS.update(outer_vars)
    lead = [] if alt else seg[:3] if seg[:1] == ["function"] else seg
    for k, t in enumerate(lead):  # 앞쪽 키워드('{ case …'·'! if …'·'then for …')를 차례로 센다
        conditional += t in ("if", "case", "while", "until", "for", "select")  # 이 안의 cd 는 실행 여부가 불확실하다
        conditional -= t in ("fi", "esac", "done") and conditional > 0
        if t == "{":
            groups_open.append(function_body and sep != "("); function_body = False
        elif t == "}" and groups_open:
            groups_open.pop()
        elif t not in KEYWORDS and t != "function" and not (seg[:1] == ["function"] and k == 1):
            break
    maybe_run = outer_maybe or conditional > 0 or any(groups_open) or any(f[1] for f in frames)  # 실행 여부가 불확실한 자리(if 안·함수 본문)
    if maybe_run:
        MAYBE_BODIES.update(SUBSTS[int(n)][1] for t in seg for n in re.findall(r"__SUBST(\d+)__", t) if int(n) < len(SUBSTS))
    bases = current
    # 명령 안에서 정한 변수(f=.env; cat $f)·값을 아는 명령 치환($(echo .env))을 펼친다. 값이 여럿이면 나머지 꼴을 바로 뒤에 끼워 같은 규칙으로 본다
    new = []
    if not isinstance(seg, Seg):
        variants = segment_variants(seg)
        changed = [v for v in variants if v != list(seg)]
        if changed:
            if len(variants) > 1 and program(split_redirects(seg)[0]) in ("cd", "pushd", "popd"):
                variants = [[t if k == 0 or t.startswith("-") else "__SUBST__" for k, t in enumerate(seg)]]  # 갈 곳이 여럿이면 모르는 곳으로
            origin = segments[index - 1] if index > 0 else ("", [], -1)
            segments[index + 1:index + 1] = [(sep, Seg(v, origin, alt=True), group) for v in variants[1:]]
            seg = Seg(variants[0], getattr(seg, "origin", None))
            segments[index] = (sep, seg, group)
            # 펼친 값이 셸 문자열이면(bash -c "$cmd", eval "$(cat x.sh)") 그 안도 명령이다
            for v in changed:
                new += [x for script in shell_scripts(split_redirects(v)[0]) for x in commands(script, 1)]
    raw = list(seg)
    words, reads, writes = split_redirects(seg)
    after = segments[index + 1][0] if index + 1 < len(segments) else ""
    record_vars(words, raw, segments[index + 1] if index + 1 < len(segments) else None,
                maybe_run or sep in ("&&", "||", "|", "|&") or after in ("|", "|&", "&"))
    seg, chdirs, xargs = unwrap(words)
    for d in chdirs:  # 리다이렉트는 바깥 셸 기준이라 원래 기준도 남긴다(넓게 본다)
        bases = bases | {os.path.normpath(os.path.join(b, os.path.expanduser(d))) for b in current}
    if not seg and not reads and not writes:
        continue
    prog = seg[0].rsplit("/", 1)[-1] if seg else ""
    args = seg[1:]
    end_opts = args.index("--") if "--" in args else len(args)
    if 0 < end_opts < len(args) and value_option(prog, args[end_opts - 1]):
        end_opts = len(args)  # 값을 받는 옵션 바로 뒤의 '--' 는 그 값이다('cp --suffix -- a lock -v') → 옵션 끝이 아니다
    operands = [a for a in args[:end_opts] if not a.startswith("-") and a != "--"] + args[end_opts + 1:]  # '--' 뒤는 '-x' 도 피연산자
    recursive = prog == "rm" and any(a in ("--recursive", "-r", "-R") or (not a.startswith("--") and re.match(r"^-[a-zA-Z]*[rR]", a)) for a in args)

    # 파이프로 받은 입력: 셸(bash·sh·source /dev/stdin)은 명령으로 실행하고, xargs 는 앞 명령의 출력(파일 목록)을 인자로 붙인다.
    # 내용을 아는 입력(echo·printf 의 글, find 가 고른 파일)은 그 명령을 만들어 바로 뒤에서 같은 규칙으로 본다. 모르면 막는다
    before = segments[index - 1] if index > 0 else ("", [], -1)
    before = before[1]["origin"] if before[0] is RESTORE else before  # 끼운 명령 뒤의 파이프는 끼우게 한 원래 명령에서 받는다
    before = getattr(raw_seg := segments[index][1], "origin", None) or before  # 같은 명령의 다른 펼침은 원래 앞 명령에서 받는다
    piped = sep in ("|", "|&") and before[2] == group
    before_words, before_reads, _ = split_redirects(before[1]) if piped else ([], [], [])
    producer = unwrap(before_words)[0] if piped else []
    pname = producer[0].rsplit("/", 1)[-1] if producer else ""
    # 앞 명령의 출력(아는 꼴만: echo·printf 의 글, cat 한 파일)
    produced = command_output(producer, stdin_of(list(before[1]), before_reads), before_reads) if piped else None
    stdin_text = stdin_of(raw, reads, produced)
    if piped and runs_input(seg):
        if produced is None:
            block = "piped-shell"; break
        new += commands(produced, 1)

    # 셸이 실행하는 스크립트 파일(bash x.sh·source x.sh·bash < x.sh·./x.sh·bash <(…))은 그 내용을 명령으로 본다.
    # 커밋된 파일은 리뷰를 거쳤으니 보지 않는다. 이 명령이 쓴 파일은 쓴 내용(echo·printf·heredoc·cat)을, 모르면(curl -o x.sh, 아직 없는 파일) 막는다
    scripts = []  # (경로, 위치 인자, 직접 실행인지)
    inline_new = []  # 지금 셸에서 도는 명령(source 한 스크립트·함수·별칭) — 작업 디렉터리를 되돌리지 않는다
    shell_cmd = seg[1:] if prog == "busybox" else seg
    shell_name = program(shell_cmd)
    file_reads = [raw[k + 1].translate(UNLITERAL) for k, t in enumerate(raw[:-1]) if t in ("<", "<>")]  # here-string 은 파일이 아니다
    if shell_name in SHELLS:
        inline, stdin_flag, all_ops = shell_call(shell_cmd)
        for ops in fd_variants(all_ops, raw):
            if not inline and ops and not stdin_flag and ops[0] not in STDIN_PATHS and not re.fullmatch(r"/(dev|proc/self)/fd/\d+", ops[0]):
                scripts.append((ops[0], ops[1:], False))
            elif not inline and file_reads and not piped:
                scripts.append((file_reads[-1], ops, False))
    elif shell_name in ("source", "."):
        ops = shell_cmd[2:] if shell_cmd[1:2] == ["--"] else shell_cmd[1:]
        if ops and ops[0] not in STDIN_PATHS:
            scripts.append((ops[0], ops[1:], False))
        elif file_reads and not piped:
            scripts.append((file_reads[-1], ops[1:], False))
    elif seg and "/" in seg[0] and not re.search(r"\$|__SUBST", seg[0]) and not re.match(r"[A-Za-z_][A-Za-z0-9_]*\+?=", seg[0]):
        scripts.append((seg[0], args, True))
    for path, params, direct in scripts:
        if is_secret_env(path):
            block = "secret-read"; break
        text = script_text(path, direct)
        if text is None:
            block = "script-unknown"; break
        # 같은 스크립트를 같은 인자·같은 본문으로는 한 번만 펼친다($0 으로 자신을 부르는 스크립트가 끝없이 커지지 않게).
        # 인자나 본문이 다르면(bash r.sh README.md; bash r.sh .env) 따로 본다
        key = (path if path.startswith("__SUBST") else frozenset(absolutes(path)), tuple(params), text)
        if not text or key in EXPANDED_SCRIPTS:
            continue
        EXPANDED_SCRIPTS.add(key)
        # source·. 는 지금 셸에서 돈다 — 그 안의 cd 가 뒤 명령에 남는다(되돌리지 않는다)
        (inline_new if shell_name in ("source", ".") else new).extend(commands(fill_positional(text, [path] + params), 1))
    if block:
        break
    # 명령 안에서 정의한 함수·별칭은 부르는 곳에서 인자를 채운 본문을 명령으로 본다(지금 셸에서 돈다 — cd 가 뒤에 남는다)
    # 펼치는 횟수는 이름마다 5번·모두 100번까지다(재귀·서로 부르는 함수가 끝없이 커지지 않게. 넘으면 더 펼치지 않는다 — 한계)
    defining = index + 2 < len(segments) and segments[index + 1][:2] == ("(", []) and segments[index + 2][0] == ")"  # 'f() …' 는 정의다(부르지 않는다)
    if prog in FUNCS and not defining and INLINED.get(prog, 0) < 5 and sum(INLINED.values()) < 100 and not over_budget():
        INLINED[prog] = INLINED.get(prog, 0) + 1
        inline_new += [x for body in FUNCS[prog] for x in commands(fill_positional(body, [prog] + args), 1)]
    if seg and seg[0] in ALIASES and INLINED.get(seg[0], 0) < 5 and sum(INLINED.values()) < 100:
        INLINED[seg[0]] = INLINED.get(seg[0], 0) + 1
        inline_new += commands(ALIASES[seg[0]] + " " + shlex.join(args), 1)
    # ssh: 원격 명령(호스트 뒤 인자)·ProxyCommand·LocalCommand 도 명령으로 본다(원격이 이 컴퓨터일 수 있다). 명령이 없으면 표준 입력을 실행한다
    if prog == "ssh":
        i, rest, opts = 0, [], []
        while i < len(args):
            a = args[i]; i += 1
            if a == "--":
                rest = args[i:]; break
            if a.startswith("-") and len(a) > 1:
                for k, c in enumerate(a[1:], 1):
                    if c in SSH_TAKES:
                        value = a[k + 1:]
                        if not value and i < len(args):
                            value = args[i]; i += 1
                        opts.append((c, value)); break
                continue
            rest = args[i - 1:]; break
        remote = [" ".join(rest[1:])] if rest[1:] else []
        for c, value in opts:
            m = re.match(r"(?i)\s*(proxycommand|localcommand|knownhostscommand|remotecommand)\s*(?:=|\s)\s*(.*)", value, re.S) if c == "o" else None
            if m:
                remote.append(m.group(2))
        has_stdin = piped or reads or heredoc_input(raw)
        made = [x for r in remote for x in commands(r, 1)]
        # 원격 명령이 없거나 표준 입력을 실행하는 셸(ssh h bash -s < x.sh)이면 입력도 명령이다
        if rest and has_stdin and (not remote or any(runs_input(split_redirects(x[1])[0]) for x in made)):
            if stdin_text is None:
                block = "piped-shell"; break
            made += commands(stdin_text, 1)
        new += made
    # GNU parallel·sem: 명령 템플릿에 입력(::: 값, 파이프 목록)을 붙여 셸로 돌린다 — xargs 처럼 본다. 옵션을 다 몰라 앞 몇 자리부터를 템플릿 후보로 본다
    if prog in ("parallel", "sem"):
        k = next((k for k, a in enumerate(args) if a in PARALLEL_SOURCES), len(args))
        head, items, unknown, source = args[:k], [], False, None
        for a in args[k:]:
            if a in PARALLEL_SOURCES:
                source = a
            elif source in (":::", ":::+"):
                items.append(a)
            else:
                unknown = True  # :::: 파일
        unknown |= any(re.fullmatch(r"-a.*|--arg-file(=.*)?|--a(rg?)?(=.*)?", a) for a in head)
        has_input = bool(items) or unknown or piped or bool(reads) or bool(heredoc_input(raw))
        only_options = all(a.startswith("-") or j and head[j - 1].startswith("-") for j, a in enumerate(head))
        for j in range(min(len(head), 6) + only_options):
            template = head[j:]
            if prog == "sem" or not has_input:
                new += commands(" ".join(template), 1) if prog == "sem" and template else []
                continue
            if not template:  # 입력 줄마다 명령이다
                if items:
                    new += [x for item in items for x in commands(item, 1)]
                elif stdin_text is None:
                    block = "piped-shell"; break
                else:
                    new += commands(stdin_text, 1)
                continue
            joined = re.sub(r"\{[^{}\s]*\}", "{}", " ".join(template))
            joined += "" if "{}" in joined else " {}"
            consumer = ["sh", "-c", joined] if re.search(r"[;&|<>()$`'\"\\\ue000-\ue0ff]", joined) else joined.split()
            feed = ("items", items) if items else None if unknown else piped_list(producer, before[0] in ("|", "|&")) if piped else None
            verdict, made = list_verdict(feed, consumer, "{}", group)
            if verdict:
                block = verdict; break
            new += made
        if block:
            break
    # 인라인 코드(python -c·node -e·heredoc·here-string·파이프로 넘긴 코드)에 .env 류 경로가 보이면 읽는 것으로 본다
    if CODE_RUNNERS.fullmatch(prog) and any(t and mentions_secret(t) for t in args + heredoc_input(raw) + ([produced] if produced else [])):
        block = "secret-read"; break
    # --env-file .env(uv run·node·docker·bun)는 .env 를 읽어 환경변수로 넣는다
    if any(is_secret_env(v) for k, a in enumerate(args) for v in
           ([a.split("=", 1)[1]] if a.startswith("--env-file=") else [args[k + 1]] if a == "--env-file" and k + 1 < len(args) else [])):
        block = "secret-read"; break
    # 이 명령이 쓰는 파일의 내용을 기록한다(뒤에서 그 파일을 셸로 실행하면 쓴 내용을 본다). 모르면 None
    # 조건부 쓰기(false && echo … > x.sh)는 실행되지 않을 수 있어 앞 내용도 가능한 내용으로 남긴다(둘 다 본다)
    maybe = maybe_run or sep in ("&&", "||") or after in ("&&", "||", "&")
    def remember(word, text, append=False):
        if "$" in word or "__SUBST" in word:
            return
        for a in absolutes(word):
            prev = WRITTEN[a] if a in WRITTEN else (read_text(a) if os.path.exists(a) else "")
            text_now = None if text is None or append and prev is None else (prev if append else "") + text
            WRITTEN[a] = text_now if not maybe or text_now == prev else None if prev is None or text_now is None else prev + "\n" + text_now
    out_text = command_output(seg, stdin_text, reads)
    for k, t in enumerate(raw[:-1]):
        if t in WRITE_REDIRECTS or t == ">&" and not re.fullmatch(r"\d+-?|-", raw[k + 1]):
            remember(raw[k + 1].translate(UNLITERAL), out_text, append=t in (">>", "&>>"))
    if prog == "tee":
        for o in operands:
            remember(o, stdin_text, append=any(a in ("-a", "--append") for a in args))
    elif prog in COPIERS and len(operands) >= 2:
        dst = operands[-1]
        dst = dst.rstrip("/") + "/" + operands[0].rstrip("/").rsplit("/", 1)[-1] if any(os.path.isdir(a) for a in absolutes(dst)) else dst
        remember(dst, file_text(operands[0]) if len(operands) == 2 else None)
    elif prog in ("sed", "perl") and any(a.startswith("--in-place") or re.match(r"^-[a-zA-Z]*i", a) for a in args) or prog in ("truncate", "patch"):
        for o in operands:
            remember(o, None)
    for a, b in zip(args, args[1:] + [""]):
        if prog == "curl" and a in ("-o", "--output") or prog == "wget" and a in ("-O", "--output-document") or prog == "dd" and a.startswith("of="):
            remember(a[3:] if a.startswith("of=") else b, None)
    if xargs is not None and seg:
        feed = piped_list(producer, before[0] in ("|", "|&")) if piped and not xargs["argfile"] else None
        verdict, made = list_verdict(feed, seg, xargs["replace"], group)
        if verdict:
            block = verdict; break
        new += made
    # fd -x·-X 는 찾은 파일을 명령에 넘긴다(find -exec 와 같다): fd 의 목록 판정(숨김 옵션·경로)으로 본다
    if prog in ("fd", "fdfind") and (k := next((k for k, a in enumerate(args) if a in ("-x", "--exec", "-X", "--exec-batch")), None)) is not None:
        consumer = unwrap([a for a in args[k + 1:] if a not in (";", "\\;")])[0]
        verdict, made = list_verdict(piped_list([prog] + args[:k], False), consumer, "{}" if any("{}" in a for a in consumer) else None, group)
        if verdict:
            block = verdict; break
        new += made
    if new or inline_new:
        made_count += len(new) + len(inline_new)
        if made_count > 20000:
            raise RecursionError("too many")  # 끝없이 만들어지면 막는다(parse-error)
        restores.append((set(current), set(previous), list(saved), list(pushed), conditional, list(frames), list(groups_open), outer_maybe))
        # 하위 셸에서 도는 명령 뒤에는 작업 디렉터리를 되돌리고, 지금 셸에서 도는 명령은 그 뒤에 둔다(cd 가 뒤 명령에 남는다)
        segments[index + 1:index + 1] = new + [(RESTORE, {"state": len(restores) - 1, "origin": (sep, words, group)}, group)] + inline_new
        rg_config = rg_config or sets_rg_config(new + inline_new)

    if prog in ("cd", "pushd", "popd"):
        target = next((a for a in args if a == "-" or not a.startswith("-")), "~")  # operands 는 '-' 를 뺀다
        new = (pushed.pop() if pushed else current | seen) if prog == "popd" else previous if target == "-" else absolutes(target)
        if "__SUBST" in target:  # cd "$(git rev-parse --show-toplevel)" 처럼 치환이 든 대상은 알 수 없다
            new = current | seen | ({TOP} if TOP else set())
        if prog == "pushd":
            pushed.append(current)
        after = segments[index + 1][0] if index + 1 < len(segments) else ""
        # 다음 명령이 cd 성공 뒤에만 돌거나(&&) 디렉터리가 있으면 확정. || 앞뒤·파이프·백그라운드면 불확실
        certain = not maybe_run and sep not in ("||", "|", "|&", "&") and after not in ("||", "|", "|&", "&") \
            and (after == "&&" or all(os.path.isdir(d) for d in new))
        previous, current = current, (new if certain else current | new)
        if len(current) > 64:
            current = set(list(current)[:64])
        seen |= current
    # cp·mv·ln·install 의 목적지·원본: -t DIR / --target-directory=DIR 이면 operands 가 전부 원본(rsync·scp 의 -t 는 다른 뜻)
    target_dir, _ = copy_target(prog, args)
    if target_dir is not None:
        sources, dest = [o for o in operands if o != target_dir], target_dir
    elif len(operands) >= 2:
        sources, dest = operands[:-1], operands[-1]
    else:
        sources, dest = [], None

    if prog == "git" and "push" in seg:
        pargs = seg[seg.index("push") + 1:]
        # --mirror·--prune 은 원격에서 로컬에 없는 브랜치를 지운다. git 은 긴 옵션 줄임(--mir)을 받는다
        if any(a == "--force" or a == "-f" or long_opt(a, "--mirror", "--prune") or (re.match(r"^-[a-zA-Z]*f[a-zA-Z]*$", a) and not a.startswith("--"))
               or (a.startswith("+") and len(a) > 1) for a in pargs):
            block = "force-push"; break
    # 설정으로 강제·mirror push 를 켜는 우회: git -c·--config-env·GIT_CONFIG_KEY_n·git config 로 remote.x.mirror,
    # '+' 로 시작하는 remote.x.push. git remote add --mirror
    if prog == "git":
        settings = [(k, v) for a, b in zip(args, args[1:] + [""]) for k, _, v in
                    [b.partition("=") if a == "-c" else a.split("=", 1)[1].partition("=") if a.startswith("--config-env=") else ("", "", "")]]
        settings += [(w.split("=", 1)[1], next((x.split("=", 1)[1] for x in words if x.startswith(f"GIT_CONFIG_VALUE_{w[15:].split('=')[0]}=")), "+"))
                     for w in words if re.match(r"GIT_CONFIG_KEY_\d+=", w)]
        settings += [(k, v) for a, b in zip(args, args[1:] + [""]) if a == "--config-env" for k, _, v in [b.partition("=")]]
        if "config" in args:
            # 값을 받는 옵션(-f .git/config·--type bool)과 하위 명령(set·add)을 건너뛰고 키·값을 고른다
            rest, cfg = args[args.index("config") + 1:], []
            takes = ("-f", "--file", "--blob", "--type", "--default", "--comment", "--value", "--file", "-t")
            j = 0
            while j < len(rest):
                a = rest[j]; j += 1
                if a in takes or a.startswith("--") and "=" not in a and long_opt(a, *takes[1:]):
                    j += 1
                elif not a.startswith("-") and not (not cfg and a in ("set", "add", "unset", "get", "replace-all")):
                    cfg.append(a)
            settings += [(cfg[0], cfg[1] if len(cfg) > 1 else "")] if cfg else []
        # 키 자리를 잘못 읽어도 놓치지 않게: 설정을 만지는 명령이면 인자 어디든 remote.x.mirror 가 있으면 막는다
        if ("config" in args or "-c" in args or any(a.startswith("--config-env") for a in args)) and any(
                re.match(r"(?i)^remote\.[^=]*\.mirror(=|$)", x) for a in args for x in [a, a.split("=", 1)[-1]]):
            block = "force-push"; break
        if any(re.match(r"(?i)^remote\..*\.mirror$", k) or re.match(r"(?i)^remote\..*\.push$", k) and (v.startswith("+") or any(a == "--config-env" or a.startswith("--config-env=") for a in args))
               for k, v in settings) or "remote" in args and any(long_opt(a, "--mirror") for a in args):
            block = "force-push"; break
    # git grep 은 기본으로 추적 파일만 보지만 --no-index·--no-exclude-standard 면 .gitignore 된 .env 도 읽는다.
    # git diff --no-index 처럼 git 이 .env 경로를 직접 받으면 읽는다
    if prog == "git" and ("grep" in args and any(long_opt(a, "--no-index", "--no-exclude-standard", min_len=6) for a in args)
                          or any(is_secret_env(a) for a in operands)):
        block = "secret-read"; break

    if any(is_secret_env(r) for r in reads):
        block = "secret-read"; break
    if prog in READERS and any(is_secret_env(a) for a in operands):
        block = "secret-read"; break
    # 파일을 받는 옵션 값('diff --from-file=.env', 'grep --file=.env')도 읽는다. --exclude=.env 같은 패턴·이름 옵션은 아니다
    if prog in READERS and any(is_secret_env(v) for v in file_option_values(args)):
        block = "secret-read"; break
    # 재귀 검색: rg·ag 는 숨김·.gitignore 파일(.env)을 기본으로 건너뛰지만, 그 옵션을 끄면 .env 를 읽는다.
    # grep -r 은 기본으로 .env 까지 읽으므로 --include 로 .env 가 아닌 파일만 고를 때만 허용한다
    if prog == "rg" and rg_config:
        block = "secret-read"; break
    if recursive_secret_read(prog, args):
        block = "secret-read"; break
    # find -exec(rm 류 말고)는 고른 파일을 그대로 넘긴다(cat·cp·timeout cat …). 동작 앞의 -name 이 .env 류와 맞지 않을 때만 허용
    if prog == "find":
        _, fwide, fbranches = find_parse(args)
        if any(b["action"] != "-delete" and (b["command"][:1] or [""])[0].rsplit("/", 1)[-1] not in REMOVERS and not non_reader(b["command"])
               and (fwide or not names_miss(b["names"], SECRET_SAMPLES)) for b in fbranches):
            block = "secret-read"; break
    if prog in COPIERS and any(is_secret_env(a) for a in sources):
        block = "secret-read"; break  # .env 를 다른 곳으로 옮겨 읽는 우회. .env 로 복사(cp .env.example .env)는 허용

    # rsync -n·--dry-run 은 아무것도 바꾸지 않는다(삭제 예정 목록만 본다)
    ropts = scan(args, RSYNC_SHORT_TAKES, RSYNC_LONG_TAKES, RSYNC_LONG_FLAGS)[0] if prog == "rsync" else []
    if any(k == "-n" or long_opt(k, "--dry-run", min_len=4) for k, _ in ropts):
        dest = None
    # 로그·배치 파일은 dry-run 이어도 쓴다
    writes += [v for k, v in ropts if v and k in ("--log-file", "--write-batch", "--only-write-batch")]
    if prog in ("sed", "perl") and any(a.startswith("--in-place") or re.match(r"^-[a-zA-Z]*i", a) for a in args):
        writes += operands
    elif prog in ("tee", "rm", "truncate", "shred", "touch"):
        writes += operands
    elif prog in COPIERS and dest is not None:
        writes.append(dest)
        if prog == "mv":
            writes += sources  # 옮기면 원본도 사라진다
    copied = []  # 실제로 쓰이는 경로
    if prog in COPIERS and dest is not None:
        # 목적지가 디렉터리면 '디렉터리/원본 이름'에 쓴다('cp x.ts frontend/src/lib/api/generated/'). rsync 는 원본 끝 '/' 면 내용을 목적지에 바로 쓴다
        no_target = any(long_opt(a, "--no-target-directory", min_len=6) or short_flags(a, "T", "St") for a in args) and prog in ("cp", "mv", "ln", "install")
        into_dir = not no_target and (target_dir is not None or dest.endswith("/") or any(os.path.isdir(a) for a in absolutes(dest)))
        for src in sources:
            copied.append(dest if (prog == "rsync" and src.endswith("/")) or not into_dir
                          else dest.rstrip("/") + "/" + src.rstrip("/").rsplit("/", 1)[-1])
        writes += copied
    hit = next((k for w in writes for p in expand(w) for k in [protected(p)] if k), None)
    # 디렉터리째 지우거나(rm -r·find -delete) 옮기면(mv 원본) 안의 보호 파일도 사라진다
    removed = operands if recursive else sources if prog == "mv" else []
    hit = hit or next((k for r in removed for p in expand(r) for k in [overlaps_protected(p)] if k), None)
    if prog == "find":
        fpaths, fwide, fbranches = find_parse(args)
        deleting = [b for b in fbranches if b["action"] == "-delete" or (b["command"][:1] or [""])[0].rsplit("/", 1)[-1] in REMOVERS]
    if prog == "find":
        # -exec 명령에 직접 쓴 경로('-exec rm backend/uv.lock \\;')는 -name 과 상관없이 그대로 쓰인다. 고른 파일({})만 -name 으로 좁혀진다
        for b in fbranches:
            exec_args = b["command"][1:]
            cmd = (b["command"][:1] or [""])[0].rsplit("/", 1)[-1]
            # 검색 패턴·치환 문자열은 경로가 아니다('-exec grep -e .env {}' 는 README 만 읽는다). 옵션은 '--' 앞에서만 옵션이다.
            # rg·ag 의 -g·--glob 는 읽을 파일을 고르는 값이라 빼지 않는다
            # 값을 받는 짧은 옵션 글자: 패턴·읽는 파일·glob(읽을 파일 고르기)·그 밖의 값.
            # ag 의 -A·-B·-C 는 다음 인자가 숫자가 아니면 값으로 먹지 않아 넣지 않는다
            short_takes = {"grep": {"e": "pattern", "f": "patfile", **dict.fromkeys("ABCDdm", "value")},
                           "rg": {"e": "pattern", "r": "pattern", "f": "patfile", "g": "glob", **dict.fromkeys("ABCEGMTjmt", "value")},
                           "ag": {"p": "file", "g": "glob", "G": "glob", "m": "value"}}.get(
                               "grep" if cmd in ("egrep", "fgrep") else cmd, {})
            # 값을 다음 인자로 받는 그 밖의 긴 옵션('--label -m x .env' 의 -m 은 라벨 값). grep·ag 는 줄임도 받고 rg 는 받지 않는다
            long_values = {"grep": ("--after-context", "--before-context", "--context", "--binary-files", "--devices", "--directories",
                                    "--exclude", "--exclude-dir", "--include", "--group-separator", "--label", "--max-count"),
                           "rg": ("--after-context", "--before-context", "--context", "--color", "--colors", "--context-separator", "--glob-not",
                                  "--dfa-size-limit", "--encoding", "--engine", "--field-context-separator", "--field-match-separator",
                                  "--generate", "--hostname-bin", "--hyperlink-format", "--max-columns", "--max-count", "--max-depth",
                                  "--max-filesize", "--path-separator", "--pre", "--pre-glob", "--regex-size-limit", "--sort", "--sortr",
                                  "--threads", "--type", "--type-add", "--type-clear", "--type-not"),
                           "ag": ("--ignore", "--ignore-dir", "--depth", "--pager", "--workers", "--max-count")}.get(
                               "grep" if cmd in ("egrep", "fgrep") else cmd, ())
            def long_value(key):
                # getopt_long 은 이름이 똑같은 옵션을 먼저 고른다: grep 의 '--binary'(-U)는 '--binary-files' 의 줄임이 아닌 플래그
                if cmd == "rg" or key in ("--binary",):
                    return key in long_values
                return key in long_values or key not in NAME_OPTIONS and long_opt(key, *long_values)
            def takes(x):
                """값을 받는 옵션이면 (종류, 붙은 값 또는 None). patfile 은 패턴을 읽는 파일(-f), 아니면 (None, None). 붙은 값이 없으면 다음 인자가 값이다.
                짧은 옵션 묶음은 getopt 처럼 왼쪽부터 읽는다: 값을 받는 첫 글자 뒤의 나머지가 값이다('-fe' 는 -f e, '-g.env' 는 -g .env)"""
                if not short_takes or x == "--" or not x.startswith("-"):
                    return None, None
                if x.startswith("--"):
                    key, eq, val = x.partition("=")
                    kind = ("pattern" if long_opt(key, "--regexp") or cmd == "rg" and long_opt(key, "--replace")
                            else "glob" if cmd in ("rg", "ag") and key in ("--glob", "--iglob")
                            else "patfile" if cmd != "ag" and long_opt(key, "--file")
                            else "file" if file_option(key) or cmd == "ag" and long_opt(key, "--path-to-ignore")
                                or cmd == "rg" and key in ("--in", "--in0")
                            else "value" if long_value(key) else None)
                    if kind is None and not eq:
                        return "maybe", None  # 모르는 긴 옵션은 다음 인자를 값(읽는 파일일 수도)으로 받을 수 있다
                    return (kind, val if eq else None) if kind else (None, None)
                for j, c in enumerate(x[1:], 1):
                    if c in short_takes:
                        return short_takes[c], x[j + 1:] or None
                    if not c.isalnum():  # 숫자는 grep 의 -NUM(문맥 줄 수)이라 건너뛰고 계속 읽는다('-5ee' 는 -5 -e e)
                        break
                return None, None
            def exec_reads(posix, eat_maybe, with_maybe=True):
                """-exec 검색 명령이 읽는 고정 경로. posix 면 첫 피연산자 뒤에서 옵션 읽기를 멈춘다(POSIXLY_CORRECT).
                eat_maybe 면 모르는 긴 옵션이 다음 인자를 값(읽는 파일)으로 먹는다고 본다"""
                at = {"pattern": set(), "patfile": set(), "file": set(), "glob": set(), "value": set()}
                inline = {"pattern": [], "patfile": [], "file": [], "glob": [], "value": []}
                k, pre, seen_operand, skip, maybe = 0, exec_args, False, 1, []
                while k < len(pre):  # 차례로 읽는다 — 패턴으로 먹힌 '-e' 는 다시 옵션이 아니다(grep -e -e .env 의 .env 는 파일)
                    if pre[k] == "--":  # 값으로 먹히지 않은 '--' 만 옵션 끝이다('grep -e -- .env' 의 '--' 는 패턴)
                        break
                    if posix and seen_operand and pre[k].startswith("-"):
                        skip = 0  # POSIX: 첫 피연산자 뒤는 '-e' 도 파일 이름이다('grep x -e .env' 는 .env 를 읽는다)
                        break
                    seen_operand = seen_operand or not pre[k].startswith("-")
                    kind, val = takes(pre[k])
                    if kind and val is not None:
                        inline[kind].append(val)
                    elif kind == "maybe" and eat_maybe and k + 1 < len(pre):
                        at["file"].add(k + 1)
                        k += 1
                    elif kind == "maybe":
                        if k + 1 < len(pre):
                            maybe.append(pre[k + 1])  # 값으로 먹혀도, 피연산자여도 읽는 쪽으로 본다(위치는 그대로 피연산자)
                    elif kind and k + 1 < len(pre):
                        # 파일을 읽는 옵션의 따로 쓴 값('-f -e', '--exclude-from .env', '--ignore-file .env')은 패턴이 아니라 읽는 파일이다
                        at[kind].add(k + 1)
                        k += 1
                    k += 1
                pre, post = exec_args[:k], exec_args[k + skip:]
                file_at = at["patfile"] | at["file"]
                globs = [pre[k] for k in at["glob"]] + inline["glob"]
                positional = [a for k, a in enumerate(pre) if not any(k in v for v in at.values()) and not a.startswith("-")] + post
                # -e·-f(붙인 값·'=' 포함)로 패턴을 줬으면 첫 인자도 파일이다. --exclude-from 같은 파일 옵션은 패턴이 아니다
                given = at["pattern"] or at["patfile"] or inline["pattern"] or inline["patfile"]
                if short_takes and not given and positional and "{}" not in positional[0]:
                    positional = positional[1:]  # -e·-f 가 없으면 첫 인자가 패턴
                reads = ([a for a in positional if "{}" not in a] + [pre[k] for k in sorted(file_at)] + inline["patfile"] + inline["file"]
                         + [a for a in maybe if "{}" not in a and with_maybe])
                if any(is_secret_env(g) or matches_secret(g, icase=True) for g in globs):
                    reads.append(".env")  # .env 류를 고르는 glob 은 그 파일을 읽는다
                return reads
            # 실행 환경의 POSIXLY_CORRECT 는 명령만 보고 알 수 없다(export POSIX""LY_CORRECT) → GNU 순서 바꾸기와 POSIX 둘 다 본다
            fixed = [r for posix in (False, True) for eat in (False, True) if short_takes or not (posix or eat) for r in exec_reads(posix, eat)]
            # 고정 디렉터리('-exec grep -r x . \;')나 경로 없이(rg 는 현재 디렉터리) 재귀 검색하면 -name 과 상관없이 트리 전체(.env 포함)를 읽는다.
            # 고른 것({})만 재귀하는 것은 -type f 로 파일만 고를 때만 그 파일만 읽는다('-name . -exec grep -r x {}' 는 트리 전체, '{}/..' 는 상위)
            only_selected = b["files"] and not exec_reads(False, False, with_maybe=False) and "{}" in exec_args \
                and not any("{}" in a and a != "{}" for a in exec_args)
            if (short_takes or cmd == "rgrep") and not only_selected and recursive_secret_read(cmd, exec_args):
                block = "secret-read"; break
            # 고른 파일({})에 쓰거나 그것을 옮긴다. 셸에 넘긴 {}('-exec sh -c "sed -i … \$0" {}')는 무엇이든 할 수 있다
            to_selected = program(b["command"]) in SHELLS and any("{}" in a for a in exec_args)
            if cmd in COPIERS:
                # 원본·목적지 역할은 {} 를 빼기 전 인자 순서로 정한다('-exec cp backend/uv.lock {}' 의 lock 은 원본)
                target, tpos = copy_target(cmd, exec_args)
                plain = [a for k, a in enumerate(exec_args) if not a.startswith("-") and k != tpos]
                csrc, cdest = (plain, target) if target is not None else (plain[:-1], plain[-1] if plain else "")
                to_selected = "{}" in (cdest or "") or cmd == "mv" and any("{}" in a for a in csrc)
                csrc = [a for a in csrc if "{}" not in a and a]
                cdest = [] if cdest is None or "{}" in cdest or not cdest else [cdest]
            # 복사는 원본만 읽는다(-exec cp {} .env 는 .env 에 쓰기만). 목적지는 아래 쓰기 검사가 본다
            read = csrc if cmd in COPIERS else fixed
            read = read + file_option_values(exec_args)
            if any(is_secret_env(a) for a in read) and not non_reader(b["command"]):
                block = "secret-read"; break
            # 지우기는 디렉터리째일 수 있어 상위도 본다. 쓰기는 단독 명령처럼 실제로 쓰는 경로만 본다:
            # 복사는 목적지(-t 값 또는 마지막 인자, mv 는 원본도), sed·perl 은 -i 일 때 입력 파일, tee·truncate·touch 는 전부
            if cmd in REMOVERS:
                written, removed_too = fixed, True
            elif cmd in COPIERS:
                written = cdest
                removed_too = False
                # mv 는 원본을 옮겨 없앤다. 디렉터리째 옮기면 안의 보호 파일도 사라진다
                hit = hit or next((k for a in csrc for x in expand(a) for k in [protected(x) or overlaps_protected(x)] if k), None) if cmd == "mv" else hit
            elif cmd in ("sed", "perl"):
                inplace = any(x.startswith("--in-place") or re.match(r"^-[a-zA-Z]*i", x) for x in exec_args)
                written, removed_too = fixed if inplace else [], False
                to_selected = inplace and any("{}" in a for a in exec_args)
            elif cmd in ("tee", "truncate", "touch"):
                written, removed_too = fixed, False
                to_selected = cmd != "touch" and any("{}" in a for a in exec_args)  # 있는 파일의 touch 는 내용을 바꾸지 않는다
            else:
                written, removed_too = [], False
            hit = hit or next((k for a in written for x in expand(a) for k in [protected(x) or (removed_too and overlaps_protected(x))] if k), None)
            # 고른 파일에 쓰면('-name uv.lock -exec sed -i … {}', 'find … | xargs sed -i') -name 이 보호 파일과 맞을 수 있을 때 찾는 경로가 보호 파일에 닿는지 본다
            if to_selected and (fwide or not names_miss(b["names"], PROTECTED_SAMPLES)):
                hit = hit or next((k for r in fpaths for p in expand(r) for k in [overlaps_protected(p, inside=True)] if k), None)
        if block:
            break
    if prog == "find" and deleting:
        # 상위 디렉터리를 지정해도 막는다. 단 지우는 가지가 모두 좁으면(보호 파일과 맞지 않는 -name, 빈 디렉터리) 보호 디렉터리나 그 안을 지정할 때만.
        # -exec rm -r 는 디렉터리를 내용째 지우므로 -type d 만으로는 좁지 않다
        def recursive_rm(b):
            return any(re.match(r"^-[a-zA-Z]*[rR]", x) or x == "--recursive" for x in b["command"][1:])
        # lock 은 파일이다: -name 이 lock 이름과 그 상위 폴더 이름 어느 것과도 맞지 않으면 lock 은 지워지지 않는다
        lock_names = {part for tree, kind in PROTECTED_TREES.items() if kind == "lock"
                      for part in os.path.join(TOP or "", tree).split("/") if part}
        def narrow(b, samples):
            return b["empty"] or (b["dirs"] and not recursive_rm(b)) or names_miss(b["names"], samples)
        gen_narrow = not fwide and all(narrow(b, PROTECTED_SAMPLES) and not recursive_rm(b) or b["empty"] for b in deleting)
        lock_narrow = not fwide and all(narrow(b, lock_names) for b in deleting)
        hit = hit or next((k for r in fpaths for p in expand(r)
                           for k in [overlaps_protected(p, inside=True, parents=not gen_narrow, lock_parents=not lock_narrow)] if k), None)
    # 디렉터리째 복사(cp -r·rsync)해 보호 디렉터리를 덮어쓰거나 그 안에 쓰는 것도 막는다
    if prog == "rsync" or (prog in COPIERS and any(COPY_RECURSIVE.match(a) or a in ("--recursive", "--archive") for a in args)):
        hit = hit or next((k for c in copied for p in expand(c) for k in [overlaps_protected(p, inside=True, lock_parents=False)] if k), None)
        deletes = any(k == "--del" or k.startswith("--delete") for k, _ in ropts)  # 옵션 값('--exclude --delete')·--delay-updates 는 아니다
        hit = hit or ("lock" if any(copy_overwrites_lock(src, c, deletes) for src, c in zip(sources, copied)) else None)
    if hit:
        block = "protected:" + hit; break

    if recursive:
        flags = "".join(a.lstrip("-") for a in args if a.startswith("-") and not a.startswith("--"))
        if "f" in flags or "--force" in args:
            ask = True  # 확인만 받는다 — 뒤 명령의 차단 판정이 우선하도록 끝까지 본다
print(block or ("rm-rf" if ask else "ok"))
PY
)

case "$verdict" in
  force-push)
    echo "강제 push 는 막혀 있습니다. 이력을 덮어써야 하면 --force-with-lease 를 쓰고, main 에는 강제 push 하지 않습니다." >&2
    exit 2 ;;
  secret-read)
    echo ".env 류는 비밀값이 있을 수 있어 읽지 않습니다. 필요한 키는 .env.example 로 확인하고, 비밀값은 사람에게 요청하세요." >&2
    exit 2 ;;
  protected:lock)
    echo "lock 파일은 직접 고치지 않습니다. 의존성은 'cd backend && uv add/remove …', 'cd frontend && pnpm add/remove …' 로 바꾸면 lock 이 같이 갱신됩니다." >&2
    exit 2 ;;
  protected:generated)
    echo "생성 API 타입(frontend/src/lib/api/generated)은 직접 고치지 않습니다. 백엔드 스키마를 고친 뒤 생성 스크립트로 다시 만드세요(AGENTS.md 명령어)." >&2
    exit 2 ;;
  piped-shell)
    echo "내용을 알 수 없는 입력을 셸에 넘기는 명령(… | sh)은 막혀 있습니다. 스크립트를 파일로 저장해 내용을 확인한 뒤 'bash 파일' 로 실행하세요." >&2
    exit 2 ;;
  script-unknown)
    echo "셸로 실행할 스크립트의 내용을 알 수 없어 막았습니다(이 명령에서 내려받거나 만든 파일, 출력을 모르는 프로세스 치환). 파일을 먼저 만들고 내용을 확인한 뒤 따로 실행하세요." >&2
    exit 2 ;;
  piped-list)
    echo "파이프로 받은 파일 목록(… | xargs 명령)이 무엇인지 알 수 없어 막았습니다. find … -exec, 파일을 직접 적은 명령, 또는 find·git ls-files 로 만든 목록을 쓰세요." >&2
    exit 2 ;;
  rm-rf)
    printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"rm -r -f 계열 명령입니다. 지울 대상이 맞는지 확인하세요."}}'
    exit 0 ;;
  ok) ;;
  *)  # parse-error 와 알 수 없는 판정은 막는다
    echo "명령을 검사하지 못해 안전을 위해 막았습니다. python3 가 필요합니다(.claude/hooks/guard-bash.sh)." >&2
    exit 2 ;;
esac
exit 0
