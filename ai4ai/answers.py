"""Shared exact-integer scoring for evaluation, RL reward and rollout audits."""
import re

SCORER_VERSION='integer-result-v3'

def integer_value(value):
    value=value.replace('\u2212','-').replace('**','').replace('__','')
    value=re.sub(r'\\(?:left|right)','',value).strip().rstrip('.').strip()
    value=value.strip('`$*_<>[]{}() \t\r\n')
    match=re.fullmatch(r'[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)',value)
    return int(value.replace(',','')) if match else None

def parse_answer(text):
    text=text.replace('\u2212','-')
    markers=list(re.finditer(r'\b(?:final\s+)?(?:answer|result)\s*(?::|：|is\b|=)\s*',text,re.I))
    fragment=text[markers[-1].end():] if markers else text
    boxed=re.findall(r'\\(?:boxed|fbox)\s*\{\s*([+-]?[\d,]+)\s*\}',fragment)
    if boxed:return integer_value(boxed[-1])
    lines=[line for line in fragment.splitlines() if line.strip('`$*_<>[]{}() \t\r\n')]
    if not lines:return None
    # Explicit final marker: accept its value/RHS with common display wrappers.
    # Without a marker, only an isolated final integer is accepted. Never take
    # the last operand from an unfinished calculation or execute model text.
    value=lines[0].rsplit('=',1)[-1] if markers else lines[-1]
    return integer_value(value)
