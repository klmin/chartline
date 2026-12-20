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
# 래퍼(timeout 5·nice -n 5·env -u X·sudo -u u 등)는 옵션·인자까지 걷어 내고, glob(.env*)은 맞는 파일까지 보며,
# 상대 경로는 훅 입력의 cwd 에서 명령 중 cd 를 따라간 디렉터리 기준으로 본다. 서브셸이 끝나면 되돌리고 cd -·pushd·popd 도 따른다.
# cd 의 성공이 불확실하면(|| 뒤, 파이프 안, 없는 디렉터리로 cd 한 뒤 ';') 이전·이후 디렉터리를 모두 기준으로 본다.
# 보호 디렉터리(또는 그 상위)를 재귀 삭제·이동·find -delete 하거나 그 안으로 재귀 복사하면 막는다.
# 한 명령 줄에 차단과 rm -rf 확인이 같이 있으면 차단이 우선한다.
#   rm 에 r·f 옵션이 함께 있음                     → 사용자에게 확인(ask)
# 한계: 변수·스크립트·별칭으로 감싼 명령, bash -c 문자열, 목록에 없는 프로그램(python 등)으로 읽고 쓰는 것,
#       주석 안의 따옴표로 줄이 묶이는 경우까지는 못 잡는다. 파이프로 넘긴 파일 목록(find | xargs grep), export 한 RIPGREP_CONFIG_PATH,
#       SECRET_SAMPLES 에 없는 이름(.env.foo)과만 맞는 --include 패턴도 못 잡는다.
#       "$(…)" 안에서 다시 열리는 따옴표·주석 문맥은 추적하지 않는다(echo "$(echo "'")" '<<EOF' 뒤 줄을 heredoc 본문으로 볼 수 있다).
#       반대로 작은따옴표 안의 $(...)·`...`(실행되지 않는 문자열)도 치환으로 보고 막는다 — 따옴표 추적은 $'...'·heredoc·주석과
#       얽혀 우회가 생기기 쉬워서, 오탐(과하게 막음)을 택했다. 막히면 문자열을 파일로 쓰거나 표현을 바꾼다.
#       최종 방어는 CI(uv sync --locked·pnpm install --frozen-lockfile·API 타입 drift 검사)와 브랜치 보호다.
# 판정 규칙은 test-hooks.sh 가 검사한다 — 규칙을 바꾸면 그 사례도 같이 고친다.
set -u
. "$(dirname "$0")/lib.sh"

cmd=$(tool_input command) || fail_closed

verdict=$(CMD="$cmd" HOOK_INPUT="$hook_input" HOOK_DIR="$(dirname "$0")" python3 - <<'PY' 2>/dev/null || echo "parse-error"
import fnmatch, glob, itertools, json, os, re, shlex, subprocess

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
# 셸 키워드 뒤가 실제 명령이다('then cat .env', 'do cat .env')
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "fi", "done", "esac"}
# 래퍼: (값을 받는 짧은 옵션, 값을 받는 긴 옵션, 명령 앞 필수 인자 수) — 'timeout 5 cat .env' 의 5 를 명령으로 보지 않게
WRAPPERS = {
    "sudo": ("ughpCDrtUT", {"--user", "--group", "--host", "--prompt", "--close-from", "--chdir", "--role", "--type", "--other-user"}, 0),
    "doas": ("uC", set(), 0),
    "env": ("uCS", {"--unset", "--chdir", "--split-string"}, 0),
    "nice": ("n", {"--adjustment"}, 0),
    "timeout": ("sk", {"--signal", "--kill-after"}, 1),
    "xargs": ("aEdILnPs", {"--arg-file", "--eof", "--delimiter", "--replace", "--max-lines", "--max-args", "--max-procs", "--max-chars"}, 0),
    "stdbuf": ("ioe", {"--input", "--output", "--error"}, 0),
    "ionice": ("cnp", {"--class", "--classdata", "--pid"}, 0),
    "exec": ("a", set(), 0),
    "time": ("fo", {"--format", "--output"}, 0),
    "command": ("", set(), 0), "nohup": ("", set(), 0), "setsid": ("", set(), 0),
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


def shell_state(line, index):
    """line[:index] 를 셸처럼 훑어 index 에서의 상태 → (따옴표, 주석 안인지, '((' 깊이, '${' 깊이).
    - 작은따옴표 안은 아무것도 세지 않는다. $'…'(ANSI-C)은 역슬래시 이스케이프를 따른다($'\\'' 는 닫힌 문자열 하나)
    - 역슬래시로 이스케이프한 글자(공백 포함)는 단어를 끊지 않는다
    - '#' 는 단어 첫 글자이고 '${…}' 밖일 때만 주석을 연다(${a:- #} 의 # 는 값이다)
    - 큰따옴표 안의 '((·${' 도 센다(확장으로 보는 쪽이 heredoc 을 덜 인정해 막는 쪽이다)"""
    quote, i, boundary = None, 0, True
    arith, params = 0, []  # params: 각 '${' 를 연 따옴표 문맥 — 같은 문맥의 '}' 만 닫는다("${HOME}" 는 닫히고 ${a:-"}"} 의 안쪽 } 는 아니다)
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
        elif line.startswith("${", i):
            params.append((quote, i + 2)); i += 1
        elif c == "}" and params and params[-1][0] == quote and (
                quote is None or not re.search(r"['\"`]|\$\(", line[params[-1][1]:i])):
            # 큰따옴표 안의 ${…} 는 안쪽에 따옴표·백틱·$( 가 없을 때만 닫는다 — 그 안의 '}' 는 bash 가 따로 묶어 확장을 닫지 않는다
            params.pop()
        boundary = quote is None and c in " \t;&|()"
        i += 1
    return quote, False, arith, len(params)


def quoted_at(line, index):
    """line[index] 가 따옴표 문자열 안인지"""
    return shell_state(line, index)[0] is not None


def in_comment(line, index):
    """line[index] 가 셸 주석 안인지"""
    return shell_state(line, index)[1]


def in_arith(line, index):
    """line[index] 가 닫히지 않은 '((' 안(산술식)이나 '${' 안(매개변수 확장: ${a#<<EOF})인지"""
    _, _, arith, param = shell_state(line, index)
    return arith > 0 or param > 0


def strip_heredocs(text):
    """heredoc 본문은 명령이 아니라 데이터다 — 본문 단어(.env 언급 등)로 오탐하지 않게 뺀다.
    다만 구분자를 따옴표로 감싸지 않은 heredoc 은 셸이 본문의 명령 치환을 실행하므로 그 본문은 따로 돌려준다"""
    out, expanded, pending = [], [], []
    lines = text.split("\n")
    for n, line in enumerate(lines):
        if pending:
            delimiter, quoted = pending[0]
            if line.strip() == delimiter:
                pending.pop(0)
            elif not quoted:
                expanded.append(line)
            continue
        # '<<' 앞에 주석을 열 수 있는 '#'(단어 첫 글자, 따옴표 밖)가 있으면 주석인지 확장 값인지(${a:- #}, $${ # })
        # 판정이 틀릴 수 있다. 어느 쪽으로 틀려도 다음 줄을 heredoc 본문으로 잘못 뺄 수 있으므로, 여기부터는 빼지 않고 전부 명령으로 본다
        first = line.find("<<")
        if first > 0 and any(c == "#" and (i == 0 or line[i - 1] in " \t;&|()") and shell_state(line, i)[0] is None
                             for i, c in enumerate(line[:first])):
            out += lines[n:]
            break
        out.append(line)
        # 구분자는 셸 단어 전체다('END-TEXT', E"OF", \EOF). 따옴표·역슬래시가 섞이면 본문을 치환하지 않는다
        pending = [(re.sub(r"['\"\\]", "", m.group(1)), bool(re.search(r"['\"\\]", m.group(1))))
                   for m in re.finditer(r"(?<!<)<<(?!<)-?[ \t]*((?:[^\s;&|<>()'\"\\]|\\.|'[^']*'|\"[^\"]*\")+)", line)
                   if not quoted_at(line, m.start()) and not in_arith(line, m.start()) and not in_comment(line, m.start())
                   and not re.fullmatch(r"\d+|=.*", m.group(1))]  # 따옴표 안·산술식($((1<<2))·((a<<=1)))의 '<<' 는 heredoc 이 아니다
    return "\n".join(out), "\n".join(expanded)


def substitutions(text):
    """$(...)·`...`·<(...) 의 안쪽 명령을 따옴표와 상관없이 꺼낸다(괄호 짝 맞춤). 바깥은 자리표시로 바꾼다"""
    inner, outer, i = [], [], 0
    while i < len(text):
        if text.startswith("$(", i) or text.startswith("<(", i) or text.startswith(">(", i):
            depth, j = 1, i + 2
            while j < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            inner.append(text[i + 2:j - 1]); outer.append(" __SUBST__ "); i = j
        elif text[i] == "`":
            j = text.find("`", i + 1)
            j = len(text) if j < 0 else j
            inner.append(text[i + 1:j]); outer.append(" __SUBST__ "); i = j + 1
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
        if quote:
            quote = None if c == quote else quote
            out.append(LITERAL.get(c, c) if quote else c)
        else:
            quote = c if c in "'\"" else None
            out.append(c)
        i += 1
    return "".join(out)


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


def commands(text, depth=0):
    """명령 하나하나를 (앞 구분자, 토큰 목록, 묶음 번호)로 나눈다 — 구분자·줄바꿈·서브셸·명령 치환 안쪽까지.
    묶음 번호는 바깥 명령이 0, 명령 치환은 하나마다 새 번호다(그 안의 cd 를 따로 따라가려고)"""
    group = next(GROUPS) if depth else 0
    body, expanded = strip_heredocs(text)
    inner, outer = substitutions(body)
    inner += substitutions(expanded)[0]  # 따옴표 없는 heredoc 본문의 $(...)·`...` 는 실행된다
    segs, sep, cur = [], "", []
    for t in tokenize(outer):
        if t in SEPARATORS:
            segs.append((sep, cur, group)); sep, cur = t, []
        else:
            cur.append(t)  # 인용된 구두점은 아직 자리표시 — 리다이렉트 판정 뒤 되돌린다
    segs.append((sep, cur, group))
    if depth < 5:
        for sub in inner:
            segs.extend(commands(sub, depth + 1))
    return segs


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
            out += [m for b in bases for m in glob.glob(os.path.join(b, os.path.expanduser(word)))]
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
    """앞의 VAR=val·셸 키워드·래퍼(옵션·옵션 값·필수 인자 포함)를 걷어 내고 (실제 명령, 래퍼가 바꾼 작업 디렉터리 목록)을 돌려준다"""
    chdirs = []
    while seg:
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]
        if seg and seg[0] in KEYWORDS:
            seg = seg[1:]
            continue
        name = seg[0].rsplit("/", 1)[-1] if seg else ""
        if name not in WRAPPERS:
            return seg, chdirs
        shorts, longs, positional = WRAPPERS[name]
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
            if name == "env" and key in ("-S", "--split-string"):
                split = value  # env -S 'cat .env' — 문자열이 곧 명령이다
            if (name, key) in (("env", "-C"), ("env", "--chdir"), ("sudo", "-D"), ("sudo", "--chdir")) and value:
                chdirs.append(value)  # env -C DIR rm x — 안쪽 명령의 상대 경로는 DIR 기준이다
        seg = seg[i + positional:]
        if split is not None:
            seg = [t.translate(UNLITERAL) for t in tokenize(split)] + seg
    return seg, chdirs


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


block, ask = None, False
segments = commands(os.environ["CMD"])
current, previous, saved, pushed, seen, conditional = {cwd}, {cwd}, [], [], {cwd}, 0
for index, (sep, seg, group) in enumerate(segments):
    if group and group != segments[index - 1][2]:
        # 명령 치환은 바깥 명령이 다 나온 뒤에 이어진다. 어느 시점에 도는지 몰라 거쳐 간 디렉터리 전부에서 시작해 안의 cd 를 따라간다
        current, previous, saved, pushed, conditional = set(seen), set(seen), [], [], 0
    head = seg[0] if seg else ""
    conditional += head in ("if", "case", "while", "until", "for", "select")  # 이 안의 cd 는 실행 여부가 불확실하다
    conditional -= head in ("fi", "esac", "done") and conditional > 0
    if sep == "(":
        saved.append(current)
    elif sep == ")" and saved and not conditional:  # case 패턴의 ')' 는 서브셸 끝이 아니다
        current = saved.pop()  # 서브셸 안의 cd 는 밖에 남지 않는다
    bases = current
    # 리다이렉트는 명령 이름 앞에도 올 수 있다('< .env cat') — 먼저 떼어 내고 나머지에서 프로그램을 정한다
    words, reads, writes = [], [], []
    i = 0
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
    seg, chdirs = unwrap(words)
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

    if prog in ("cd", "pushd", "popd"):
        target = next((a for a in args if a == "-" or not a.startswith("-")), "~")  # operands 는 '-' 를 뺀다
        new = (pushed.pop() if pushed else current | seen) if prog == "popd" else previous if target == "-" else absolutes(target)
        if "__SUBST__" in target:  # cd "$(git rev-parse --show-toplevel)" 처럼 치환이 든 대상은 알 수 없다
            new = current | seen | ({TOP} if TOP else set())
        if prog == "pushd":
            pushed.append(current)
        after = segments[index + 1][0] if index + 1 < len(segments) else ""
        # 다음 명령이 cd 성공 뒤에만 돌거나(&&) 디렉터리가 있으면 확정. || 앞뒤·파이프·백그라운드면 불확실
        certain = not conditional and sep not in ("||", "|", "|&", "&") and after not in ("||", "|", "|&", "&") \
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
    # rg 는 설정 파일(RIPGREP_CONFIG_PATH)로도 옵션을 받는다 — unwrap 이 VAR= 를 떼기 전의 words 로 본다
    if prog == "rg" and any(w.startswith("RIPGREP_CONFIG_PATH=") for w in words):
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
            if cmd in COPIERS:
                # 원본·목적지 역할은 {} 를 빼기 전 인자 순서로 정한다('-exec cp backend/uv.lock {}' 의 lock 은 원본)
                target, tpos = copy_target(cmd, exec_args)
                plain = [a for k, a in enumerate(exec_args) if not a.startswith("-") and k != tpos]
                csrc, cdest = (plain, target) if target is not None else (plain[:-1], plain[-1] if plain else "")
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
                written = fixed if any(x.startswith("--in-place") or re.match(r"^-[a-zA-Z]*i", x) for x in exec_args) else []
                removed_too = False
            elif cmd in ("tee", "truncate", "touch"):
                written, removed_too = fixed, False
            else:
                written, removed_too = [], False
            hit = hit or next((k for a in written for x in expand(a) for k in [protected(x) or (removed_too and overlaps_protected(x))] if k), None)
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
  rm-rf)
    printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"rm -r -f 계열 명령입니다. 지울 대상이 맞는지 확인하세요."}}'
    exit 0 ;;
  parse-error)
    echo "명령을 검사하지 못해 안전을 위해 막았습니다. python3 가 필요합니다(.claude/hooks/guard-bash.sh)." >&2
    exit 2 ;;
esac
exit 0
