"""Validated age for the assessment date; never default unknown age to adult."""
from datetime import date
import re
from .chronic_duration import reference_date


def age_years(value):
    if type(value) is int:
        return value if 0 <= value <= 130 else None
    if isinstance(value,str) and re.fullmatch(r"\d{1,3}",value.strip()):
        return age_years(int(value))
    return None


def age_from_profile(profile):
    profile = profile or {}
    for key in ("date_of_birth","dob"):
        try:
            born = date.fromisoformat(profile.get(key,""))
            today = date.fromisoformat(reference_date())
            if born <= today:
                return age_years(today.year-born.year-((today.month,today.day)<(born.month,born.day)))
        except (TypeError,ValueError):
            pass
    return age_years(profile.get("age"))


def parse_age_reply(reply):
    text=(reply or "").strip().lower().replace("’","'")
    text=re.sub(r"^(?:i am|i'm|my age is|age(?: is)?)[ :]*","",text)
    text=re.sub(r"\s*(?:years? old|years?)$","",text).strip(" .!")
    numeric=age_years(text)
    if numeric is not None:
        return numeric
    units={word:i for i,word in enumerate(("zero","one","two","three","four","five","six","seven","eight","nine","ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen"))}
    tens=dict(zip(("twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"),range(20,100,10)))
    if text in units:
        return units[text]
    parts=text.replace("-"," ").split()
    if parts and parts[0] in tens and (len(parts)==1 or len(parts)==2 and parts[1] in units and 0<units[parts[1]]<10):
        return tens[parts[0]]+(units[parts[1]] if len(parts)==2 else 0)
    return None


def known_age(answers):
    age = age_years((answers.get("AGE01") or {}).get("value"))
    return age if age is not None else age_years((answers.get("PDD01") or {}).get("age_at_assessment"))
