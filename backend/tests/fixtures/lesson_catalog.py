"""A small practice catalog for lesson tests (shape of src.services.lessons.catalog.Practice)."""

import uuid

from src.services.lessons.catalog import Practice


def P(term, level, posture, tags=(), cited=True):
    return Practice(
        term,
        term.title(),
        f"{term} tr",
        f"{term} en",
        level,
        frozenset(tags),
        posture,
        str(uuid.uuid5(uuid.NAMESPACE_URL, term)) if cited else None,
    )


CATALOG = {
    p.term_id: p
    for p in [
        P("tadasana", "beginner", "standing"),
        P("balasana", "beginner", "kneeling", ["deep_knee_flexion"]),
        P("dandasana", "beginner", "seated"),
        P("baddha_konasana", "beginner", "seated"),
        P("virabhadrasana_ii", "beginner", "standing"),
        P("trikonasana", "beginner", "standing"),
        P("vrksasana", "beginner", "standing", ["balance"]),
        P("bhujangasana", "beginner", "prone", ["backbend", "prone"]),
        P("gomukhasana", "intermediate", "seated", ["deep_knee_flexion"]),
        P("hanumanasana", "advanced", "seated"),
        P("halasana", "beginner", "supine", ["inversion", "deep_forward_bend"]),  # "Basic" in the book, still out
        P("bakasana", "intermediate", "arm_support", ["arm_balance"]),
        P("sukhasana", "beginner", "seated", cited=False),  # no citation -> never in a plan
        P("savasana", "beginner", "supine"),
    ]
}
