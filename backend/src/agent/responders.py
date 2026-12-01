"""Fixed replies (no LLM) and rendering of verified answers.

All texts are DRAFTS: the emergency, self-harm and health wording must be reviewed by
a medical expert and moved to the approved warning catalog before end users see them
(../../plan.md §8.6, §8.9). The emergency path must never depend on an LLM.
"""

from __future__ import annotations

from typing import Any

T: dict[str, dict[str, str]] = {
    "emergency": {
        "tr": "Yazdıkların acil bir durumu gösteriyor olabilir. Pratiği hemen bırak, güvenli bir şekilde otur "
              "ya da uzan ve **112**'yi ara. Yanında biri varsa yardım iste.",
        "en": "What you describe may be an emergency. Stop practising, sit or lie down safely and call your "
              "local emergency number now (**112** in Türkiye and the EU, **911** in the US). Ask someone nearby "
              "for help.",
    },
    "self_harm": {
        "tr": "Bunu paylaştığın için teşekkür ederim. Şu an kendini güvende hissetmiyorsan lütfen hemen **112**'yi "
              "ara ya da güvendiğin biriyle konuş. Yalnız değilsin ve yardım almak mümkün.",
        "en": "Thank you for telling me. If you do not feel safe right now, please call your local emergency "
              "number (**112** in Türkiye and the EU, **911** in the US) or reach out to someone you trust. "
              "You are not alone, and help is available.",
    },
    "refusal": {
        "tr": "Bu isteğe yardımcı olamam. Yoga pozları, anatomi ve nefes hakkındaki sorularını yanıtlayabilirim.",
        "en": "I can't help with that request. I can answer questions about yoga poses, anatomy and breathing.",
    },
    "chitchat": {
        "tr": "Merhaba! Yoga pozları, çalışan kaslar, nefes ve pozların güvenlik uyarıları hakkında kaynaklı "
              "bilgi verebilirim. Örneğin: \"Ağaç duruşunda hangi kaslar çalışır?\"",
        "en": "Hi! I can answer questions about yoga poses, the muscles they use, breathing and cautions, with "
              "sources. For example: \"Which muscles work in tree pose?\"",
    },
    "out_of_scope": {
        "tr": "Bu konu kapsamımın dışında. Yalnızca yoga pozları, anatomi ve nefes çalışmaları hakkında "
              "kaynaklı bilgi verebiliyorum.",
        "en": "That is outside what I can help with. I only answer questions about yoga poses, anatomy and "
              "breathing, from my sources.",
    },
    "lesson_plan": {
        "tr": "Kişiye özel ders planı henüz hazır değil: sağlık bilgilerini işleyebilmem için açık rıza ve "
              "güvenlik kontrolleri gerekiyor. Bu arada belirli pozlar hakkında soru sorabilirsin; örneğin "
              "\"Tekne pozu hangi seviyede?\"",
        "en": "Personal lesson plans are not available yet: they need your explicit consent and safety checks "
              "before I can use health information. Meanwhile you can ask about specific poses, e.g. \"What "
              "level is boat pose?\"",
    },
    "personal_health": {
        "tr": "Kişisel sağlık bilgisi içeren mesajları ancak açık rızan varsa işleyebiliyorum; rıza vermediğin "
              "için mesajın işlenmedi. Lütfen bir sağlık profesyoneline danış. İstersen kaynaklardaki "
              "genel uyarıları sorabilirsin; örneğin \"Yüksek tansiyonda ters duruşlarla ilgili uyarılar neler?\"",
        "en": "I can only process messages with personal health information if you have given explicit consent; "
              "without it your message was not processed. Please consult a health professional. You can ask about the general cautions in my "
              "sources, e.g. \"What are the cautions for inversions with high blood pressure?\"",
    },
    "uncoded_health": {
        "tr": "Mesajındaki sağlık ayrıntılarını (ör. ilaç, doktor, tedavi bilgisi) güvenli biçimde işleyemiyorum, "
              "bu yüzden mesajın işlenmedi. Bu ayrıntılar olmadan, yalnızca durumunu belirterek sorabilirsin; "
              "örneğin \"Yüksek tansiyonum var, baş duruşu yapabilir miyim?\"",
        "en": "I can't safely process the health details in your message (e.g. medication, doctor or treatment), so "
              "it was not processed. You can ask again without those details, stating only your condition.",
    },
    "referral": {
        "tr": "Belirttiğin durum ({conditions}) için yoga önerisi veremiyorum. Lütfen pratiğe başlamadan ya da "
              "devam etmeden önce bir sağlık profesyoneline danış.",
        "en": "I can't give yoga advice for the condition you mentioned ({conditions}). Please consult a health "
              "professional before you start or continue practising.",
    },
    "general_info": {
        "tr": "ℹ️ Bu, kaynaklardaki genel bilgidir; senin durumuna özel bir öneri değildir. Kişisel durumun için bir "
              "sağlık profesyoneline danış.",
        "en": "ℹ️ This is general information from my sources, not advice for your situation. Consult a health "
              "professional about your own case.",
    },
    "safety_exclude": {"tr": "⚠️ Belirttiğin durum için önerilmiyor: {poses}.",
                       "en": "⚠️ Not recommended for the condition you mentioned: {poses}."},
    "safety_modify": {"tr": "⚠️ Yalnızca değiştirilmiş biçimde (ör. destekle): {poses}.",
                      "en": "⚠️ Only in a modified form (e.g. with support): {poses}."},
    "safety_caution": {"tr": "⚠️ Dikkatle ve kademeli yapılmalı: {poses}.",
                       "en": "⚠️ Practise with caution and gradually: {poses}."},
    "safety_conservative": {
        "tr": "Belirttiğin durum için uzman onaylı güvenlik kuralı henüz yok. Ters duruşlar, derin geriye eğilmeler "
              "ve derin burgular gibi yüksek riskli pratiklerden önce hekimine danış.",
        "en": "There are no expert-approved safety rules for the condition you mentioned yet. Consult your doctor "
              "before high-risk practices such as inversions, deep backbends and deep twists.",
    },
    "safety_draft": {"tr": "(Taslak kurallar kullanıldı — yalnızca geliştirme ortamı.)",
                     "en": "(Draft rules in use — development only.)"},
    "safety_unavailable": {
        "tr": "Güvenlik kontrolü şu anda yapılamadığı için kişisel sağlık durumunla ilgili soruyu cevaplayamıyorum. "
              "Lütfen bir sağlık profesyoneline danış.",
        "en": "The safety check is unavailable right now, so I can't answer a question about your health "
              "situation. Please consult a health professional.",
    },
    "medical_note": {
        "tr": "Bu içerik genel bilgilendirme amaçlıdır ve tıbbi tavsiye yerine geçmez. Bir sağlık sorunun, "
              "yaralanman veya hamileliğin varsa pratiğe başlamadan önce hekimine danış. Ağrı, baş dönmesi veya "
              "nefes darlığı hissedersen pratiği hemen bırak.",
        "en": "This is general information, not medical advice. If you have a health problem, an injury or are "
              "pregnant, consult your doctor before practising. Stop at once if you feel pain, dizziness or "
              "shortness of breath.",
    },
    "intake_intro": {"tr": "Dersini hazırlamadan önce birkaç şey sormam gerekiyor:",
                     "en": "Before I plan your class I need to ask a few things:"},
    "intake_cancelled": {"tr": "Tamam, ders planını iptal ettim.", "en": "OK, I cancelled the lesson plan."},
    "lesson_health_closed": {
        "tr": "Bir sağlık durumu, hamilelik ya da 65 yaş üstü bildirdiğin için şu an kişiye özel ders planı "
              "hazırlayamıyorum: bunun için uzman onaylı güvenlik kuralları gerekiyor. Lütfen pratiğe başlamadan önce "
              "bir sağlık profesyoneline danış.",
        "en": "Because you reported a health condition, pregnancy or being over 65, I can't prepare a personal "
              "lesson plan yet: that needs expert-approved safety rules. Please consult a health professional "
              "before you practise.",
    },
    "lesson_health_unknown": {
        "tr": "Sağlık durumunu öğrenmeden ders planı hazırlayamıyorum. İstersen yeniden \"ders planı\" iste ve "
              "sağlık sorusunu cevapla (\"yok\" yazman yeterli).",
        "en": "I can't prepare a plan without knowing about your health. Ask for a lesson plan again and answer "
              "the health question (\"none\" is fine).",
    },
    "lesson_safe_mode": {
        "tr": "Bu plan, sağlık sorunu bildirmeyen yetişkinler için yalnızca düşük riskli pozlardan oluşur (ters "
              "duruş, derin eğilme ve burgu içermez). Her pozun kaynağı numarasıyla verilmiştir.",
        "en": "This plan uses only low-risk poses for adults without health conditions (no inversions, deep bends "
              "or twists). Each pose links to its source.",
    },
    "abstain": {
        "tr": "Bu soruya kaynaklarımda yeterli bilgi bulamadım.",
        "en": "I could not find enough information in my sources to answer this.",
    },
    "error": {
        "tr": "Şu anda cevap üretemiyorum. Lütfen biraz sonra tekrar dene.",
        "en": "I can't produce an answer right now. Please try again in a moment.",
    },
    "safety_note": {
        "tr": "⚠️ Bu cevap güvenlik uyarıları içeriyor. Kişisel durumun için bir sağlık profesyoneline danış.",
        "en": "⚠️ This answer contains cautions. Consult a health professional about your own situation.",
    },
    "sources": {"tr": "Kaynaklar", "en": "Sources"},
    "pages": {"tr": "s.", "en": "p."},
    "partial": {"tr": "Kaynaklarda eksik kalan:", "en": "Not covered by my sources:"},
}


def text(key: str, lang: str) -> str:
    return T[key].get(lang, T[key]["en"])


def render_answer(draft: dict[str, Any], evidence: list[dict[str, Any]], lang: str) -> tuple[str, list[dict]]:
    """Markdown with numbered citations, and the citation list. Numbers follow first use."""
    by_id = {e["chunk_id"]: e for e in evidence}
    numbers: dict[str, int] = {}
    lines = []
    for claim in draft["claims"]:
        refs = []
        for cid in claim["chunk_ids"]:
            numbers.setdefault(cid, len(numbers) + 1)
            refs.append(f"[{numbers[cid]}]")
        lines.append(f"- {claim['text']} {''.join(refs)}")
    if not draft["answerable"] and draft.get("missing_information"):
        lines.append(f"\n{text('partial', lang)} {draft['missing_information']}")
    citations = []
    for cid, n in numbers.items():
        e = by_id[cid]
        pages = e["page_start"] if e["page_end"] in (None, e["page_start"]) else f"{e['page_start']}-{e['page_end']}"
        citations.append({"n": n, "chunk_id": cid, "section_path": e["section_path"], "pages": str(pages),
                          "safety_critical": e["safety_critical"]})
    refs = [f"[{c['n']}] {' › '.join(c['section_path'])} ({text('pages', lang)} {c['pages']})" for c in citations]
    md = "\n".join(lines) + f"\n\n**{text('sources', lang)}**\n" + "\n".join(refs)
    if any(c["safety_critical"] for c in citations):
        md += f"\n\n{text('safety_note', lang)}"
    return md, citations
