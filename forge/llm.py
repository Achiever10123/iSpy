"""Groq chat client: JSON replies, pacing, retries. Set BOOKFORGE_MOCK=1 to test without Groq."""
import contextlib
import json
import math
import os
import re
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent


def _load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_load_env()
API = "https://api.groq.com/openai/v1/chat/completions"
_last = {}  # provider -> time of its last request (for pacing)


class LLMError(RuntimeError):
    pass


def mock_on():
    return os.environ.get("BOOKFORGE_MOCK") == "1"


# Two providers can be used: Groq (GROQ_API_KEY) and Google Gemini (GEMINI_API_KEY). Whichever have a key in
# .env are tried in this order: Gemini first (its free allowance is much larger), then Groq's models. When one
# model's daily allowance is used up iSpy moves on to the next by itself. LLM_PRIMARY=groq puts Groq first.
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/openai/models"
KEYVAR = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY"}
URLS = {"groq": API, "gemini": GEMINI_URL}
NAMES = {"groq": "Groq", "gemini": "Gemini"}
FALLBACKS = ""  # no automatic drop to a weaker model for book writing
_dead = {}       # model -> time when it may be tried again
_gem = {}        # remembered Gemini model name


def _provider(model):
    return "gemini" if str(model).startswith("gemini") else "groq"


def _has_key(prov):
    v = os.environ.get(KEYVAR[prov], "").strip()
    return bool(v) and not v.startswith("your_") and v != "paste_your_key_here"


def _discover_gemini(lite=False):
    """The newest 'flash' (or 'flash-lite') model this key can use. Google renames its models often, so none is hard-coded."""
    try:
        r = requests.get(GEMINI_MODELS_URL, headers={"Authorization": "Bearer " + os.environ["GEMINI_API_KEY"].strip()}, timeout=20)
        ids = [str(x.get("id", "")).replace("models/", "") for x in r.json().get("data", [])] if r.status_code == 200 else []
    except (requests.RequestException, ValueError, AttributeError, KeyError):
        ids = []
    skip = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "imagen", "veo",
            "learnlm", "gemma", "exp", "thinking", "customtools")
    cands = [i for i in ids if i.startswith("gemini") and "flash" in i and ("lite" in i) == lite and not any(x in i for x in skip)]
    stable = [i for i in cands if "preview" not in i] or cands
    return max(stable, key=lambda i: [int(x) for x in re.findall(r"\d+", i)] or [0]) if stable else ("gemini-flash-lite-latest" if lite else "gemini-flash-latest")


def gemini_model():
    m = os.environ.get("GEMINI_MODEL", "").strip()
    if m:
        return m
    if "m" not in _gem:
        _gem["m"] = _discover_gemini()
    return _gem["m"]


def _chain():
    groq = []
    if _has_key("groq") or not _has_key("gemini"):
        groq = [os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()]
        for m in os.environ.get("GROQ_FALLBACK_MODELS", FALLBACKS).split(","):
            if m.strip() and m.strip() not in groq:
                groq.append(m.strip())
    gem = [gemini_model()] if _has_key("gemini") else []
    groq_first = os.environ.get("LLM_PRIMARY", "").strip().lower() == "groq"
    return groq + gem if (groq_first or not gem) else gem + groq


def _fast_chain():
    """Small quick models for menial jobs (book type detection), with the writing models as back-up."""
    fast = []
    if _has_key("groq"):
        fast.append(os.environ.get("GROQ_FAST_MODEL", "openai/gpt-oss-20b").strip())
    if _has_key("gemini"):
        m = os.environ.get("GEMINI_FAST_MODEL", "").strip()
        if not m:
            if "lite" not in _gem:
                _gem["lite"] = _discover_gemini(lite=True)
            m = _gem["lite"]
        fast.append(m)
    return fast + [m for m in _chain() if m not in fast]


def model_name(fast=False):
    if mock_on():
        return "test mode (no Groq)"
    chain, now = (_fast_chain() if fast else _chain()), time.time()
    return next((m for m in chain if _dead.get(m, 0) <= now), chain[0])


def _next_model(current, wait_sec, fast=False):
    """Mark `current` as used up and return the next model that still has allowance (None if there is none)."""
    chain = _fast_chain() if fast else _chain()
    if current not in chain:  # e.g. the web-research model: no substitutes
        return None
    _dead[current] = time.time() + (wait_sec or 86400)
    now = time.time()
    return next((m for m in chain if _dead.get(m, 0) <= now), None)


def _with_model(body, model):
    """The same request for another model. Models that 'think' before answering bill that hidden thinking against
    the daily allowance, so ask them to think briefly (GROQ_REASONING / GEMINI_REASONING = low | medium | high)."""
    b = dict(body, model=model)
    if _provider(model) == "gemini":
        effort = os.environ.get("GEMINI_REASONING", "low").strip()
    else:
        effort = os.environ.get("GROQ_REASONING", "low").strip() if model.startswith("openai/gpt-oss") else ""
    if effort:
        b["reasoning_effort"] = effort
    else:
        b.pop("reasoning_effort", None)
    return b


def _parse(text):
    text = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    return json.loads(text)


# ---------- live status for the app (waits, retries) and usage counters ----------
STATUS = None          # the app sets this to a function(message) to show what is happening
USAGE = {"tokens": 0, "calls": 0, "requests_left": None, "tokens_left": None}


_limit = threading.local()  # per-session time budget for a button press


@contextlib.contextmanager
def live(show=None, seconds=None):
    """Show what the AI connection is doing, and give up after `seconds` instead of waiting silently."""
    global STATUS
    STATUS = show
    _limit.end = time.time() + seconds if seconds else None
    try:
        yield
    finally:
        STATUS = None
        _limit.end = None


def _left():
    end = getattr(_limit, "end", None)
    return None if end is None else end - time.time()


def _out_of_time(why):
    raise LLMError("%s, so iSpy stopped waiting. Check your internet connection, or test your key on the "
                   "Tools tab, then press the button again." % why)


def say(msg):
    print("[iSpy] " + msg, flush=True)
    if STATUS:
        try:
            STATUS(msg)
        except Exception:
            pass


def _status(msg):
    """Update the on-screen status without filling the console."""
    if STATUS:
        try:
            STATUS(msg)
        except Exception:
            pass


def _post(name, url, **kw):
    """requests.post in the background, so the screen can show '<name> is thinking' and count the seconds."""
    box = {}

    def run():
        try:
            box["r"] = requests.post(url, **kw)
        except BaseException as e:  # handed back to the caller below
            box["e"] = e

    t = threading.Thread(target=run, daemon=True)
    t0 = time.time()
    print("[iSpy] %s is thinking..." % name, flush=True)
    t.start()
    while t.is_alive():
        _status("%s is thinking... %d s" % (name, time.time() - t0))
        t.join(1)
    if "e" in box:
        raise box["e"]
    return box["r"]


def _wait(seconds, why):
    """Sleep in steps so the app can show a countdown."""
    if _left() is not None and seconds >= _left():
        _out_of_time(why)
    end = time.time() + seconds
    while True:
        left = end - time.time()
        if left <= 0:
            break
        say("%s - retrying in %d s" % (why, math.ceil(left)))
        time.sleep(min(5, left))


def _secs(text):
    """'try again in 7m12.5s' / '1h2m' / '850ms' -> seconds (None if absent)."""
    g = re.search(r"retry(?:Delay)?\W{1,6}(?:in\W{0,3})?([\d.]+)s", text or "", re.I)  # Gemini: "retryDelay": "34s"
    if g:
        return float(g.group(1))
    m = re.search(r"try again in ((?:\d+h)?(?:\d+m(?!s))?(?:[\d.]+s)?(?:[\d.]+ms)?)", text or "")
    if not m or not m.group(1):
        return None
    t = 0.0
    for num, unit in re.findall(r"([\d.]+)(h|ms|m|s)", m.group(1)):
        t += float(num) * {"h": 3600, "m": 60, "s": 1, "ms": .001}[unit]
    return t


def _human(sec):
    sec = int(sec)
    if sec >= 3600:
        return "%dh %02dm" % (sec // 3600, sec % 3600 // 60)
    return "%dm %02ds" % (sec // 60, sec % 60) if sec >= 60 else "%ds" % sec


def _err(r):
    try:
        j = r.json()
        j = j[0] if isinstance(j, list) and j else j  # Gemini sometimes wraps the error in a list
        e = j.get("error", {}) if isinstance(j, dict) else {}
        return str(e.get("message", "")), str(e.get("code", "") or e.get("status", "") or e.get("type", ""))
    except ValueError:
        return r.text[:400], ""


SAVED = " Everything already written is saved; press the button again to carry on from where it stopped."


def _limit_text(prov, what, model, sec):
    when = (" - it resets in about %s" % _human(sec)) if sec else ""
    if prov == "gemini":
        return ("Gemini's daily %s limit for %s is used up%s. Options: wait until it resets (Google resets free "
                "allowances at midnight Pacific time), add a Groq key to the .env file as a second source, or "
                "enable billing in Google AI Studio." % (what, model, when))
    return ("Groq's daily %s limit for %s is used up%s. Options: wait until then, add a Gemini key to the .env "
            "file as a second source, switch GROQ_MODEL in .env to another model (each model has its own "
            "daily limit), or upgrade your Groq plan." % (what, model, when))


def _call(body, timeout=150, switch=True, fast=False):
    """POST to the AI provider with pacing and retries; returns the reply text. When a model's daily allowance
    is used up (or the model is gone) it carries on with the next model in the chain. Raises LLMError with a
    plain explanation when it can't continue (key, daily limit, request too big...)."""
    err, slow = "unknown", 0
    for attempt in range(7):
        model = body.get("model", "")
        prov = _provider(model)
        name, key = NAMES[prov], os.environ.get(KEYVAR[prov], "").strip()
        if not _has_key(prov):
            raise LLMError("No %s key. Paste it into the .env file next to app.py (%s=...), then restart iSpy."
                           % (name, KEYVAR[prov]))
        gap = float(os.environ.get(prov.upper() + "_MIN_GAP", "2.5" if prov == "groq" else "4"))
        wait = gap - (time.time() - _last.get(prov, 0.0))
        if wait > 0:
            time.sleep(wait)
        _last[prov] = time.time()
        if _left() is not None:
            if _left() < 1:
                _out_of_time("The AI service did not answer in time (%s)" % err)
            timeout = min(timeout, _left())
        try:
            r = _post(name, URLS[prov], headers={"Authorization": "Bearer " + key}, json=body, timeout=timeout)
        except requests.Timeout:
            err = "%s failed: no answer after %d s" % (name, timeout)
            slow += 1
            if slow >= 3:  # don't sit through seven silent time-outs
                raise LLMError(err + ", three times in a row. Try again in a few minutes." + SAVED)
            _wait(10 * slow, err)
            continue
        except requests.RequestException as e:
            err = "%s failed: no connection (%s)" % (name, e.__class__.__name__)
            _wait(10 * (attempt + 1), err)
            continue
        for h, k in (("x-ratelimit-remaining-requests", "requests_left"), ("x-ratelimit-remaining-tokens", "tokens_left")):
            if r.headers.get(h, "").isdigit():
                USAGE[k] = int(r.headers[h])
        msg, code = _err(r) if r.status_code != 200 else ("", "")
        low = msg.lower()
        if r.status_code == 401 or r.status_code == 403 or (prov == "gemini" and r.status_code == 400 and "api key" in low):
            how = ("Make a new key at console.groq.com/keys" if prov == "groq" else
                   "Make a new key at aistudio.google.com/apikey")
            raise LLMError("%s rejected the API key (it may be mistyped, deleted or expired). %s, paste it into the "
                           ".env file, then restart iSpy." % (name, how))
        if r.status_code == 404 or "decommissioned" in low or "does not exist" in low or "is not found" in low:
            if prov == "gemini":
                _gem.clear()  # look the model up again next time
            nxt = _next_model(model, None, fast) if switch else None
            if nxt:
                say("%s doesn't offer %s - switching to %s" % (name, model, nxt))
                body = _with_model(body, nxt)
                continue
            raise LLMError("%s doesn't offer the model '%s' (any more). Set %s in the .env file to a current "
                           "model, then restart." % (name, model, "GEMINI_MODEL" if prov == "gemini" else "GROQ_MODEL"))
        if r.status_code == 413 or "request too large" in low or "reduce your message size" in low:
            if body.get("max_tokens", 0) > 3000:  # shrink the reply budget and try again
                body = dict(body, max_tokens=int(body["max_tokens"] * .6))
                say("Request too big for this %s plan - trying again with a shorter reply" % name)
                continue
            raise LLMError("This request is bigger than your %s plan allows per minute. Use fewer research notes, "
                           "a smaller page range per part, or a model with higher limits." % name + SAVED)
        if r.status_code == 429:
            raw = (msg + " " + r.text).lower()
            sec = _secs(msg) or _secs(r.text) or (float(r.headers["retry-after"]) if r.headers.get("retry-after", "").replace(".", "", 1).isdigit() else None)
            daily = ("per day" in raw or "perday" in raw or "(tpd)" in raw or "(rpd)" in raw or "daily" in raw)
            if daily or (sec and sec > 180):
                nxt = _next_model(model, sec, fast) if switch else None
                if nxt:
                    say("The daily allowance for %s is used up - carrying on with %s" % (model, nxt))
                    body = _with_model(body, nxt)
                    continue
                raise LLMError(_limit_text(prov, "token" if "token" in raw else "request", model, sec) + SAVED)
            err = "%s failed: per-minute limit reached" % name
            _wait(min(max(sec or 15 * (attempt + 1), 3) + 1, 180), err)
            continue
        if r.status_code >= 500:
            err = "%s failed: server problem (%d)" % (name, r.status_code)
            _wait(15 * (attempt + 1), err)
            continue
        if r.status_code == 400 and ("reasoning" in low or "thinking" in low) and "reasoning_effort" in body:
            body = {k: v for k, v in body.items() if k != "reasoning_effort"}  # this model doesn't take the setting
            continue
        if r.status_code == 400 and ("json" in low or code == "json_validate_failed"):
            err = "the model returned broken JSON"
            say("The model's answer was cut off or malformed - asking again")
            continue
        if r.status_code == 400 and ("context" in low or "too long" in low or "maximum" in low):
            raise LLMError("The request was too long for the model (%s). Try fewer pages per part or turn web "
                           "research off for this book." % msg[:200] + SAVED)
        if r.status_code != 200:
            raise LLMError("%s error %d: %s" % (name, r.status_code, msg[:300] or r.text[:300]) + SAVED)
        try:
            data = r.json()
            USAGE["tokens"] += int((data.get("usage") or {}).get("total_tokens", 0))
            USAGE["calls"] += 1
            return data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, TypeError, IndexError):
            err = "unexpected reply from " + name
    raise LLMError("The AI service kept failing (%s). Wait a few minutes and press the button again." % err + SAVED)


def chat_json(system, prompt, temperature=0.7, max_tokens=8000, fast=False):
    if mock_on():
        from . import mock
        return mock.respond(system, prompt)
    body = _with_model({"temperature": temperature, "max_tokens": max_tokens,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
                       model_name(fast))
    for _ in range(3):
        try:
            data = _parse(_call(_with_model(body, model_name(fast)), fast=fast))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            return data
        except ValueError:
            say("The model's answer wasn't valid JSON - asking again")
            continue
    raise LLMError("The model kept returning broken JSON. Press the button again." + SAVED)


def research(system, prompt):
    """Web-researched notes using Groq's built-in browser search tool. Plain text."""
    if mock_on():
        from . import mock
        return mock.research(prompt)
    model = os.environ.get("GROQ_RESEARCH_MODEL", "openai/gpt-oss-120b")
    body = {"model": model, "temperature": 0.2, "tools": [{"type": "browser_search"}], "tool_choice": "required",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if model.startswith("groq/compound"):  # an old .env setting naming the retired system
        body["model"] = "openai/gpt-oss-120b"
    return _call(body, timeout=300, switch=False).strip()


def test_providers():
    """One tiny request per provider that has a key, to show on the Tools tab that the keys and models work."""
    out = []
    for prov in ("groq", "gemini"):
        if not _has_key(prov):
            out.append({"provider": NAMES[prov], "model": "", "ok": False, "message": "No key in the .env file (%s)." % KEYVAR[prov]})
            continue
        model = gemini_model() if prov == "gemini" else os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()
        body = _with_model({"temperature": 0, "max_tokens": 400, "response_format": {"type": "json_object"},
                            "messages": [{"role": "user", "content": 'Reply only with this JSON: {"ok": true}'}]}, model)
        t0 = time.time()
        try:
            ok = _parse(_call(body, timeout=60, switch=False)).get("ok") is True
            out.append({"provider": NAMES[prov], "model": model, "ok": ok, "message":
                        ("Works (%.1f s)." % (time.time() - t0)) if ok else "Answered, but not in the expected form."})
        except (LLMError, ValueError) as e:
            out.append({"provider": NAMES[prov], "model": model, "ok": False, "message": str(e).replace(SAVED, "")})
    return out
