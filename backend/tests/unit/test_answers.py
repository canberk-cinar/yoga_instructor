import uuid
from types import SimpleNamespace

from src.agents.qa.nodes import build_user_message, verify
from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.llm_client import Tier
from src.agents.shared.schemas import GroundedAnswer


def chunk(content="People with vertigo should practice near a wall.", path=("Vrksasana", "Cautions"), safety=True):
    return SimpleNamespace(
        chunk_id=uuid.uuid4(),
        content=content,
        section_path=list(path),
        page_start=47,
        page_end=47,
        safety_critical=safety,
    )


def test_user_message_numbers_sources_and_escapes_text():
    msg = build_user_message("Ağaç <duruşu>?", [chunk("a < b & c"), chunk(path=("Navasana", "Working"))])
    assert '<source id="S1" path="Vrksasana &gt; Cautions" pages="47">' in msg
    assert '<source id="S2" path="Navasana &gt; Working"' in msg
    assert "a &lt; b &amp; c" in msg and "Ağaç &lt;duruşu&gt;?" in msg


def test_verify_drops_invented_citations_and_unsupported_claims():
    sources = [chunk(), chunk()]
    answer = GroundedAnswer(
        answerable=True,
        claims=[
            {"text": "Practice near a wall.", "source_ids": ["S1", "S9"]},  # S9 does not exist
            {"text": "Invented fact.", "source_ids": ["S7"]},  # nothing valid left
            {"text": "Both sources.", "source_ids": ["S2", "S1", "S2"]},  # duplicates collapsed
        ],
    )
    claims, dropped_citations, dropped_claims = verify(answer, sources)
    assert [c.text for c in claims] == ["Practice near a wall.", "Both sources."]
    assert claims[0].chunk_ids == [sources[0].chunk_id]
    assert claims[1].chunk_ids == [sources[1].chunk_id, sources[0].chunk_id]
    assert (dropped_citations, dropped_claims) == (2, 1)


async def test_fake_provider_cites_given_sources_only():
    fake = FakeLLMProvider(max_claims=1)
    user = build_user_message("q", [chunk("First sentence. Second one.")])
    result = await fake.generate_structured(tier=Tier.strong, system="s", user=user, schema=GroundedAnswer)
    assert result.parsed.claims[0].text == "First sentence."
    assert result.parsed.claims[0].source_ids == ["S1"]
    empty = await fake.generate_structured(
        tier=Tier.strong, system="s", user="<sources>\n</sources>", schema=GroundedAnswer
    )
    assert empty.parsed.answerable is False
