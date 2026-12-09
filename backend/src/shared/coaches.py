"""The coaches a user can choose from, and what each one is allowed to do.

A coach is configuration, not a separate agent: every coach runs the same graph (safety, privacy,
grounded answers), narrowed by its profile:

- `domain`: which sources it may cite (`sources.domain`). A coach whose domain has no sources yet is
  not ready and says so locally instead of guessing.
- `personal_health`: whether it may use a user's health conditions. Only Lina has the condition ×
  practice safety matrix; every other coach answers general questions only and sends personal
  health details to a professional. Red flags and emergencies are handled for every coach.
- `lesson_plans`: whether it can build a structured plan (the planner is yoga-specific).
- `intent_router`: whether the yoga intent router runs. Coaches without it go straight to retrieval,
  and the evidence threshold (calibrated on yoga) decides whether there is anything to answer from.

The descriptions are display copy for the client; the registry is the one list of valid slugs.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_COACH = "lina"

_GROUNDING = (
    "You work only from the numbered sources in the user message; they are excerpts from reference "
    "material about {topic}. You have no other knowledge for this task."
)


@dataclass(frozen=True, slots=True)
class Coach:
    slug: str
    name: str
    domain: str
    topic_en: str  # used inside prompts
    topic_tr: str  # used inside user-facing replies ("... hakkındaki sorularını yanıtlayabilirim")
    focus: dict[str, str]  # language -> short label shown on the card
    description: dict[str, str]  # language -> card text
    personal_health: bool = False
    lesson_plans: bool = False
    intent_router: bool = False  # the LLM router (yoga scope + intents) exists only for Lina; others go to retrieval
    answer_intro: str = ""  # first paragraph of the answer prompt; empty -> built from the topic

    def intro(self) -> str:
        if self.answer_intro:
            return self.answer_intro
        return f"You are {self.name}, a coach for {self.topic_en} in a coaching product. " + _GROUNDING.format(
            topic=self.topic_en
        )


COACHES: dict[str, Coach] = {
    c.slug: c
    for c in (
        Coach(
            slug="lina",
            name="Lina",
            domain="yoga",
            topic_en="yoga poses, anatomy and breathing",
            topic_tr="yoga pozları, anatomi ve nefes",
            focus={"tr": "Yoga & mobilite", "en": "Yoga & mobility"},
            description={
                "tr": "Sakin ve destekleyici. Duruşu, esnekliği ve sakatlık önlemeyi önceler.",
                "en": "Calm and supportive. Puts posture, flexibility and injury prevention first.",
            },
            personal_health=True,
            lesson_plans=True,
            intent_router=True,
            answer_intro=(
                "You answer questions about yoga poses, anatomy and breathing for a yoga instruction product. "
                "You work only from the numbered sources in the user message; they are excerpts from an "
                "anatomy-of-yoga reference book. You have no other knowledge for this task."
            ),
        ),
        Coach(
            slug="atlas",
            name="Atlas",
            domain="strength",
            topic_en="strength training and hypertrophy",
            topic_tr="kuvvet antrenmanı ve kas gelişimi",
            focus={"tr": "Kuvvet & hipertrofi", "en": "Strength & hypertrophy"},
            description={
                "tr": "Net ve veri odaklı. Her seti kaydeder, ağırlığı ne zaman artıracağını söyler.",
                "en": "Direct and data-driven. Logs every set and tells you when to add weight.",
            },
        ),
        Coach(
            slug="tempo",
            name="Tempo",
            domain="running",
            topic_en="running and conditioning",
            topic_tr="koşu ve kondisyon",
            focus={"tr": "Koşu & kondisyon", "en": "Running & conditioning"},
            description={
                "tr": "Enerjik ve motive edici. Nabız bölgeleriyle dayanıklılığını adım adım artırır.",
                "en": "Energetic and motivating. Builds endurance step by step with heart-rate zones.",
            },
        ),
        Coach(
            slug="nova",
            name="Nova",
            domain="nutrition",
            topic_en="fat loss and nutrition",
            topic_tr="yağ yakımı ve beslenme",
            focus={"tr": "Yağ yakımı & beslenme", "en": "Fat loss & nutrition"},
            description={
                "tr": "Gerçekçi ve alışkanlık odaklı. Antrenmanı beslenme ve uykuyla birlikte planlar.",
                "en": "Realistic and habit-focused. Plans training together with nutrition and sleep.",
            },
        ),
    )
}


def get_coach(slug: str | None) -> Coach:
    """The coach for `slug` (None -> the default). Unknown slugs raise KeyError: validate first."""
    return COACHES[slug or DEFAULT_COACH]
