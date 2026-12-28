import re, os, sys, json, ctypes, platform, unicodedata
from collections import defaultdict
from enum import Enum
from colorama import init, Fore, Back, Style
from jsonc_parser.parser import JsoncParser

init(autoreset=True)

class OffsetType(Enum):
    RVA = "RVA"
    OFFSET = "Offset"
    VA = "VA"

def header_info():
    lines = [
        "Tool: Unity Dump Offset Updater",
        "Author: DS Gaming (Mr D)",
        "Telegram: @shopdsgm",
        "Email: tuandungmobile06@gmail.com",
        "Shop Hack: https://shopdsgm.vn",
        "Web Tools: https://tool.shopdsgm.vn"
    ]
    width = max(len(line) for line in lines) + 2
    output = ["╔" + "═" * width + "╗"]
    output += [f"║ {line.ljust(width - 1)}║" for line in lines]
    output.append("╚" + "═" * width + "╝")
    print(Back.BLACK + Fore.LIGHTRED_EX + "\n".join(output) + "\n" + Style.RESET_ALL)

def enter_exit():
    try:
        if sys.stdin.isatty():
            input("\nNhấn Enter để thoát...")
    except:
        pass

def is_debugging():
    if platform.system() != "Windows":
        return False
    try:
        return ctypes.windll.kernel32.IsDebuggerPresent()
    except Exception:
        return False

def normalize(name: str) -> str:
    if not name:
        return name

    prefix = re.match(r'^_+', name)
    suffix = re.search(r'_+$', name)

    prefix = prefix.group(0) if prefix else ''
    suffix = suffix.group(0) if suffix else ''

    core = name[len(prefix):]
    if suffix:
        core = core[:-len(suffix)]

    core = re.sub(r'[^a-zA-Z0-9_]+', '_', core)

    return f"{prefix}{core}{suffix}"

def sanitize_macro_name(filename):
    base = os.path.basename(filename)
    base = unicodedata.normalize('NFD', base).encode('ascii', 'ignore').decode('utf-8')
    return re.sub(r'[^A-Z0-9]', '_', base.upper()).strip('_')

def matches_name(expected: str, actual: str) -> bool:
    if expected == actual:
        return True

    if expected.startswith("_") or actual.startswith("_"):
        return False

    if len(actual) > 1 and not actual[0].isalnum():
        if actual[1:] == expected:
            return True

    m = re.match(r"<[^>]*>(.+)", actual)
    if m and m.group(1) == expected:
        return True

    return False

def is_identifier_char(c: str) -> bool:
    return c.isalnum() or c == '_'

def matches_class_name(expected: str, actual: str) -> bool:
    if expected == actual:
        return True

    if expected.startswith("_") or actual.startswith("_"):
        return False

    m = re.match(r"<[^>]*>(.+)", actual)
    if m:
        actual = m.group(1)
    elif len(actual) > 1 and not actual[0].isalnum():
        actual = actual[1:]

    expected_clean = expected.replace(" ", "")
    actual_clean = actual.replace(" ", "")

    if actual_clean.startswith(expected_clean):
        suffix = actual_clean[len(expected_clean):]
        if not suffix:
            return True
        char_after = suffix[0]
        char_before = expected_clean[-1]
        if char_after == '.':
            return False
        if not is_identifier_char(char_after) or not is_identifier_char(char_before):
            return True

    return False

def matches_declaration_phrase(expected: str, declaration: str) -> bool:
    expected = expected.strip()
    if not expected:
        return False

    if re.fullmatch(r"[A-Za-z_]\w*", expected):
        return False
    
    parts = re.split(r"\s+", expected)
    pattern = r"\s+".join(re.escape(part) for part in parts)

    if re.match(r"\w", expected[0]):
        pattern = r"(?<!\w)" + pattern

    if re.match(r"\w", expected[-1]):
        pattern += r"(?!\w)"

    return re.search(pattern, declaration) is not None

def extract_namespace_class_blocks(source_code):
    pattern = re.compile(r"// Namespace: (.*?)\n(.*?)(?=(// Namespace:|\Z))", re.DOTALL)
    return [{"namespace": ns.strip(), "content": content} for ns, content, _ in pattern.findall(source_code)]

def extract_all_class_blocks(namespace_blocks, class_name, target_namespace):
    results = []
    for block in namespace_blocks:
        if not matches_name(target_namespace, block["namespace"]):
            continue
        matches = re.finditer(r"(class|struct)\s+(\S+)", block["content"])
        for m in matches:
            found_name = m.group(2)
            if matches_class_name(class_name, found_name):
                start = m.end()
                end = block["content"].find("\n}", start)
                if end != -1:
                    results.append((block["namespace"], block["content"][start:end]))
    return results

def _skip_non_code(text: str, i: int) -> int:
    n = len(text)
    if text[i] == '@' and i + 1 < n and text[i + 1] == '"':
        i += 2
        while i < n:
            if text[i] == '"':
                if i + 1 < n and text[i + 1] == '"':
                    i += 2
                    continue
                return i + 1
            i += 1
        return n

    if text[i] in ('"', "'"):
        quote = text[i]
        i += 1
        while i < n:
            if text[i] == '\\':
                i += 2
                continue
            if text[i] == quote:
                return i + 1
            i += 1
        return n

    if text[i:i + 2] == '/*':
        end = text.find('*/', i + 2)
        return end + 2 if end != -1 else n

    return i

def _iter_code_positions(text: str):
    """Yield (index, char, is_top_level) outside strings, chars, and block comments."""
    n = len(text)
    paren_depth = 0
    bracket_depth = 0
    brace_depth = 0
    i = 0

    while i < n:
        next_i = _skip_non_code(text, i)
        if next_i != i:
            i = next_i
            continue

        ch = text[i]
        if ch == '(':
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
            paren_depth += 1
        elif ch == ')':
            if paren_depth > 0:
                paren_depth -= 1
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
        elif ch == '[':
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
            bracket_depth += 1
        elif ch == ']':
            if bracket_depth > 0:
                bracket_depth -= 1
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
        elif ch == '{':
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
            brace_depth += 1
        elif ch == '}':
            if brace_depth > 0:
                brace_depth -= 1
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
        else:
            yield i, ch, paren_depth == 0 and bracket_depth == 0 and brace_depth == 0
        i += 1

def _has_matching_angle_close(text: str, start: int) -> bool:
    """Return True if '<' at start closes as a balanced generic angle list before any expression delimiter."""
    angle_depth = 0
    for i, ch, is_top_level in _iter_code_positions(text[start:]):
        if not is_top_level:
            continue
        if ch in ('=', ';') or text[start + i:start + i + 2] in ('&&', '||'):
            return False
        if ch == '<':
            angle_depth += 1
        elif ch == '>':
            angle_depth -= 1
            if angle_depth == 0:
                return True
    return False

def _extract_method_name(prefix: str) -> str:
    prefix = prefix.rstrip()
    if not prefix:
        return ""

    end = len(prefix)
    if prefix.endswith('>'):
        depth = 0
        i = end - 1
        while i >= 0:
            if prefix[i] == '>':
                depth += 1
            elif prefix[i] == '<':
                depth -= 1
                if depth == 0:
                    j = i - 1
                    while j >= 0 and not prefix[j].isspace():
                        j -= 1
                    return prefix[j + 1:end]
            i -= 1

    j = end - 1
    while j >= 0 and not prefix[j].isspace():
        j -= 1
    return prefix[j + 1:end]

def parse_method_signature(line_func: str):
    """Extract (method_name, raw_params) from a C# method declaration line."""
    cur_paren_start = None
    last_paren = None

    for i, ch, is_top_level in _iter_code_positions(line_func):
        if line_func[i:i + 2] == '//':
            break
        if not is_top_level:
            continue
        if ch in ('{', ';') or line_func[i:i + 2] == '=>':
            break
        if (
            last_paren is not None
            and ch == 'w'
            and (i == 0 or not is_identifier_char(line_func[i - 1]))
            and re.match(r"where\s+\w+\s*:", line_func[i:])
        ):
            break
        if ch == '(':
            cur_paren_start = i
        elif ch == ')' and cur_paren_start is not None:
            last_paren = (cur_paren_start, i)
            cur_paren_start = None

    if last_paren is None:
        return None

    paren_start, paren_end = last_paren
    method_name = _extract_method_name(line_func[:paren_start])
    if not method_name:
        return None
    return method_name, line_func[paren_start + 1:paren_end]

def split_method_params(params: str) -> list[str]:
    """Split a C# parameter list on top-level commas, preserving generics, arrays, tuples, and literals."""
    if not params or not params.strip():
        return []

    result = []
    start = 0
    angle_depth = 0

    for i, ch, is_top_level in _iter_code_positions(params):
        if not is_top_level:
            continue
        if ch == '<':
            if angle_depth > 0 or _has_matching_angle_close(params, i):
                angle_depth += 1
        elif ch == '>' and angle_depth > 0:
            angle_depth -= 1
        elif ch == ',' and angle_depth == 0:
            piece = params[start:i].strip()
            if piece:
                result.append(piece)
            start = i + 1

    tail = params[start:].strip()
    if tail:
        result.append(tail)
    return result

def strip_default_value(param: str) -> str:
    """Drop a trailing '= default' clause without splitting inside literals or brackets."""
    for i, ch, is_top_level in _iter_code_positions(param):
        if is_top_level and ch == '=':
            return param[:i].strip()
    return param.strip()

def make_unique_var_name(base_name: str, used_names: set[str]) -> str:
    """Return base_name if unused, otherwise append 1, 2, ... until unique."""
    if base_name not in used_names:
        used_names.add(base_name)
        return base_name

    index = 1
    while f"{base_name}{index}" in used_names:
        index += 1
    unique_name = f"{base_name}{index}"
    used_names.add(unique_name)
    return unique_name

def load_json_or_jsonc(base_name: str):
    jsonc_path = f"{base_name}.jsonc"
    json_path = f"{base_name}.json"

    if os.path.isfile(jsonc_path):
        with open(jsonc_path, "r", encoding="utf-8") as f:
            return JsoncParser.parse_file(f.name)

    if os.path.isfile(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)

    raise FileNotFoundError(f"Không tìm thấy {jsonc_path} hoặc {json_path}")

header_info()
if is_debugging():
    print("Phát hiện sử dụng debug tool, tool sẽ tự động đóng!")
    enter_exit()

try:
    config = load_json_or_jsonc("config")
except Exception as e:
    print(Back.BLACK + Fore.RED + f"[-] Không thể mở file config (.json/.jsonc): {e}" + Style.RESET_ALL)
    enter_exit()

required_keys = ["file_path", "output_file", "offset_type", "obfuscate", "avoid_dup"]
for key in required_keys:
    if key not in config:
        print(Back.BLACK + Fore.RED + f"[-] Thiếu key: {key} trong config.json" + Style.RESET_ALL)
        enter_exit()

file_path = config["file_path"]
output_file = config["output_file"]
offset_type = OffsetType(config["offset_type"])
obfuscate = config["obfuscate"]
avoid_dup = config["avoid_dup"]

if not isinstance(obfuscate, bool):
    print(Back.BLACK + Fore.RED + "[-] 'obfuscate' trong config.json phải là true/false" + Style.RESET_ALL)
    enter_exit()

if not isinstance(avoid_dup, bool):
    print(Back.BLACK + Fore.RED + "[-] 'avoid_dup' trong config.json phải là true/false" + Style.RESET_ALL)
    enter_exit()

try:
    function = load_json_or_jsonc("function")
except Exception as e:
    print(Back.BLACK + Fore.RED + f"[-] Không thể mở file function (.json/.jsonc): {e}" + Style.RESET_ALL)
    enter_exit()

if not isinstance(function, dict):
    print(Back.BLACK + Fore.RED + "[-] function.json phải là object" + Style.RESET_ALL)
    enter_exit()

if not os.path.isfile(file_path):
    print(Back.BLACK + Fore.RED + f"[-] Không tìm thấy file: {file_path}" + Style.RESET_ALL)
    enter_exit()

try:
    with open(file_path, "r", encoding="utf-8") as f:
        source_code = f.read()
except Exception as e:
    print(Back.BLACK + Fore.RED + f"[-] Không thể đọc file: {file_path}" + Style.RESET_ALL)
    print(f"Lỗi: {e}")
    enter_exit()

namespace_blocks = extract_namespace_class_blocks(source_code)
output_fields = defaultdict(lambda: defaultdict(list))
output_methods = defaultdict(lambda: defaultdict(list))
ns_original_name = {}
cls_original_name = {}
used_var_names = set()

for ns, classes in function.items():
    if all(not matches_name(ns, block["namespace"]) for block in namespace_blocks):
        print(Back.BLACK + Fore.RED + f"[-] Không tìm thấy namespace: {ns}" + Style.RESET_ALL)
        continue

    for class_name, targets in classes.items():
        class_blocks = extract_all_class_blocks(namespace_blocks, class_name, ns)
        if not class_blocks:
            print(Back.BLACK + Fore.RED + f"[-] Không tìm thấy class/struct: {class_name}" + Style.RESET_ALL)
            continue

        norm_class = normalize(class_name)
        norm_ns = normalize(ns) if ns else "Global"

        for field in targets.get("fields", []):
            field_name = re.match(r"<(.+?)>", field).group(1) if "<" in field and ">" in field else field
            norm_field = normalize(field_name)

            pattern = re.compile(r"(?:public|private|protected|internal|static|readonly|volatile|const|new|unsafe|fixed|extern|\s)+[\w<>,\[\]\.]+\s+(\S+)\s*(?:\(|;|\[).*?//\s*0x([0-9A-Fa-f]+)")
            field_found = False

            for class_ns, class_body in class_blocks:
                for match in pattern.finditer(class_body):
                    found_raw, offset = match.group(1), match.group(2)

                    backing_match = re.match(r"<(.+?)>k__BackingField", found_raw)
                    found_name = backing_match.group(1) if backing_match else found_raw

                    if matches_name(field_name, found_name) or matches_declaration_phrase(field_name, match.group(0)):
                        field_offset = f'ENCRYPTOFFSET("0x{offset}")' if obfuscate else '0x' + offset
                        prefix_class = f"_{norm_class}" if avoid_dup else norm_class
                        norm_field = normalize(found_name)
                        ns_original_name[norm_ns] = ns
                        cls_original_name[norm_class] = class_name
                        var_name = make_unique_var_name(f"{prefix_class}_{norm_field}", used_var_names)
                        output_fields[norm_ns][norm_class].append(
                            f'uint64_t {var_name} = {field_offset};'
                        )
                        print(Back.BLACK + Fore.LIGHTGREEN_EX + "[+]" + Fore.LIGHTYELLOW_EX + " Field" +
                              Fore.LIGHTMAGENTA_EX + f" {norm_class}" + Fore.WHITE + "::" +
                              Fore.CYAN + f"{field_name} " + Fore.WHITE + "=>" +
                              Fore.LIGHTGREEN_EX + f" 0x{offset}" + Style.RESET_ALL)
                        field_found = True
                        break
                if field_found:
                    break

            if not field_found:
                print(Back.BLACK + Fore.RED + f"[-] Không tìm thấy field: {field_name} trong class: {class_name}" + Style.RESET_ALL)

        method_overloads = defaultdict(int)

        for m in targets.get("methods", []):
            method_overloads[m["name"]] += 1

        for method in targets.get("methods", []):
            raw_name = method["name"]
            search_name = raw_name
            norm_method = normalize(search_name)
            param_count = method.get("args", 0)

            method_found = False
            wrong_param_count = False

            for class_ns, class_body in class_blocks:
                lines = class_body.splitlines()
                for i in range(len(lines) - 1):
                    line_rva = lines[i].strip()
                    line_func = lines[i + 1].strip()

                    if not (line_rva.startswith("// RVA:") or line_rva.startswith("// Offset:") or line_rva.startswith("// VA:")):
                        continue

                    parsed_sig = parse_method_signature(line_func)
                    if not parsed_sig:
                        continue
                    found_method, params = parsed_sig
                    if not (matches_name(search_name, found_method) or matches_declaration_phrase(search_name, line_func)):
                        continue

                    rva_match = re.search(r"RVA: (\S+) Offset: (\S+) VA: (\S+)", line_rva)
                    if rva_match:
                        rva, offset, va = rva_match.groups()
                        param_list = split_method_params(params)
                        if len(param_list) == param_count:
                            val = {"RVA": rva, "Offset": offset, "VA": va}[offset_type.value]
                            method_offset = f'ENCRYPTOFFSET("{val}")' if obfuscate else val
                            prefix_class = f"_{norm_class}" if avoid_dup else norm_class
                            norm_method = normalize(found_method)
                            ns_original_name[norm_ns] = ns
                            cls_original_name[norm_class] = class_name

                            if method_overloads[raw_name] > 1 and param_list:
                                param_names = []
                                for p in param_list:
                                    p = strip_default_value(p)
                                    tokens = p.split()
                                    if len(tokens) >= 2:
                                        param_name = normalize(tokens[-1])
                                        if param_name:
                                            param_names.append(param_name)
                                if param_names:
                                    norm_method += "_" + "_".join(param_names)

                            var_name = make_unique_var_name(f"{prefix_class}_{norm_method}", used_var_names)
                            output_methods[norm_ns][norm_class].append(
                                f'uint64_t {var_name} = {method_offset};'
                            )
                            print(Back.BLACK + Fore.LIGHTGREEN_EX + "[+]" + Fore.LIGHTCYAN_EX + " Method" +
                                  Fore.LIGHTMAGENTA_EX + f" {norm_class}" + Fore.WHITE + "::" +
                                  Fore.CYAN + f"{search_name}" + Fore.YELLOW + f" ({param_count}) " +
                                  Fore.WHITE + "=>" + Fore.LIGHTGREEN_EX + f" {val}" + Style.RESET_ALL)
                            method_found = True
                            break
                        else:
                            wrong_param_count = True

                if method_found:
                    break

            if not method_found:
                msg = f"sai tham số ({param_count})" if wrong_param_count else "không tìm thấy"
                print(Back.BLACK + Fore.RED + f"[-] {msg} method: {search_name} trong class: {class_name}" + Style.RESET_ALL)

macro_guard = sanitize_macro_name(output_file)
output_lines = [f"#ifndef {macro_guard}", f"#define {macro_guard}\n"]

output_lines.append("\n////////////////////////////////////////////////////////////")
output_lines.append("// === FIELDS ===")
for ns, classes in output_fields.items():
    output_lines.append(f"// ===== Namespace: {ns_original_name.get(ns, ns)} =====")
    for cls, lines in classes.items():
        output_lines.append(f"// --- Class: {cls_original_name.get(cls, cls)} ---")
        output_lines.extend(lines)

output_lines.append("\n////////////////////////////////////////////////////////////")
output_lines.append("// === METHODS ===")
for ns, classes in output_methods.items():
    output_lines.append(f"// ===== Namespace: {ns_original_name.get(ns, ns)} =====")
    for cls, lines in classes.items():
        output_lines.append(f"// --- Class: {cls_original_name.get(cls, cls)} ---")
        output_lines.extend(lines)

output_lines.append(f"\n\n///// Tool Update Offset Dump Unity By DS Gaming - Mr D /////")
output_lines.append(f"\n#endif // {macro_guard}")

with open(output_file, "w", encoding="utf-8") as f:
    f.write("\n".join(output_lines))

print("\n==================== DONE ====================")
enter_exit()
