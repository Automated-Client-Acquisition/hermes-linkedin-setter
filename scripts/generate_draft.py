#!/usr/bin/env python3
"""
LinkedIn Message Draft Generator -- Creates stage-appropriate messages.
Uses lead data and conversation context to generate personalized drafts.
Stage 1 (openers) uses LLM to avoid truncated/broken template output.
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_schema import get_lead, get_conversation, queue_draft, get_conn

# Stage templates with placeholders
STAGE_TEMPLATES = {
    0: {
        'name': 'Connect',
        'variants': {
            'A': '',  # Blank connection request
            'B': 'hey {first_name}, saw your work on {hook}. would love to connect.'
        }
    },
    1: {
        'name': 'Open',
        'variants': {
            'A': 'hey {first_name}, {hook}?',
            'B': '{first_name} quick one, {hook}?'
        }
    },
    2: {
        'name': 'Filter Intent',
        'variants': {
            'A': 'are you more focused on {option_a} or {option_b} right now?',
            'B': "curious -- are you currently {option_a} or {option_b}?"
        }
    },
    3: {
        'name': 'Diagnose',
        'variants': {
            'A': 'that makes sense. how is {current_state} working out for you?',
            'B': 'nice. when you look at {current_state}, what would you change if you could?'
        }
    },
    4: {
        'name': 'Frame',
        'variants': {
            'A': "that's a common pattern when {situation}. ever thought about {solution_area}?",
            'B': "i see that a lot with {situation}. have you explored {solution_area}?"
        }
    },
    5: {
        'name': 'Qualify',
        'variants': {
            'A': 'if there was a way to {outcome}, would that be worth a conversation?',
            'B': "what if {outcome}? worth exploring?"
        }
    },
    6: {
        'name': 'Earn the Right',
        'variants': {
            'A': 'we had a similar setup -- {proof_point}. worth a quick look?',
            'B': '{proof_point}. could show you how that works if you want.'
        }
    },
    7: {
        'name': 'Book',
        'variants': {
            'A': "i've got {time_a} or {time_b} this week. which works better for you?",
            'B': "how about {time_a}? if not, {time_b} works too."
        }
    },
    8: {
        'name': 'Nurture',
        'variants': {
            'A': 'looking forward to chatting on {call_date}. in the meantime, {resource} might be useful.',
            'B': "see you {call_date}! quick heads up -- {reminder}."
        }
    }
}

# Proof points (from ACA's actual results)
PROOF_POINTS = [
    "one of our clients, a 3-person agency doing $15K/mo, went from 1-2 calls/week to 11 booked calls in their first 2 weeks",
    "we replaced Smartlead + Apollo + Clay for one founder and cut their stack cost from $7,000/mo to $0.66/inbox",
    "first qualified meeting in 11 days or you don't pay -- that's the guarantee"
]


def _generate_opener_with_llm(lead, conv):
    """Generate a stage-1 opener that follows Cedric's formula:

    Hey {first_name}, Noticed your interest in {topic} on a {post}.
    We built {product}, {value_prop}, mind if I send you the link?

    Short, offer-first, low pressure. Like a peer sharing something useful.
    """
    first_name = lead.get('first_name') or lead.get('full_name', '').split()[0]
    hook = lead.get('personalization_hook') or ''
    title = lead.get('title') or ''

    # Extract a short topic from the hook
    import re as _re
    short_topic = hook
    for prefix in ["saw you on", "caught your comment on", "noticed you on", "saw you in"]:
        if prefix in hook.lower():
            idx = hook.lower().find(prefix) + len(prefix)
            short_topic = hook[idx:].strip().lstrip("'\"")
            short_topic = _re.sub(r"^\w+['\u2019]s (post|thread|comment|resource)\s*(about)?\s*", "", short_topic)
            break
    # Clean and shorten
    short_topic = short_topic.replace('\n', ' ').strip()
    short_topic = _re.sub(r'\s+', ' ', short_topic)
    short_topic = short_topic[:60].strip()

    prompt = (
        f"Write a LinkedIn message to {first_name}. "
        f"Context: They engaged with a post about: {short_topic} "
        f"Their profile: {title} "
        f"\n\n"
        f"FORMAT (follow this exactly):\n"
        f"\"hey {first_name}, noticed your interest in [topic] on a post. "
        f"we built free signals, delivered directly to your mailbox daily, "
        f"mind if i send you the link?\"\n"
        f"\n"
        f"RULES:\n"
        f"- Always start with 'hey {first_name},' (everything lowercase, including the name)\n"
        f"- Reference what they engaged with specifically using the topic from the "
        f"context. If the post was about ABM, say 'ABM'. If it was about building "
        f"a fractional SDR, say 'fractional sdr setup'. Be specific, not generic — "
        f"'noticed vanesa's post about sdr teams doing outreach backwards' not "
        f"'noticed your interest in sdr'. 3-6 words that capture the actual topic.\n"
        f"- The middle sentence is the offer. Keep it short and specific.\n"
        f"- End with 'mind if i send you the link?' or similar low-pressure ask.\n"
        f"- Lowercase only. No periods after 'hey {first_name}'. "
        f"No emojis. No em dashes.\n"
        f"- Max 3 sentences. Shorter is better.\n"
        f"- Sound like you typed it on a phone -- direct, slightly rough, "
        f"no fluff, no polish.\n"
        f"- Every message must include an offer to share something useful.\n"
        f"- Vary the offer wording slightly: 'mind if i send you the link', "
        f"'happy to drop the link if you want', 'let me know if you want the link', "
        f"'want me to send it over?'\n"
        f"- The audience is GTM engineers and growth operators — technical, "
        f"builders who run outbound systems. They're not traditional salespeople. "
        f"They care about efficiency, automation, signals, and stack consolidation.\\n"
        f"- The offer is ALWAYS about buying signals. Not AI tools, not workflows, "
        f"not lead research — buying signals specifically. "
        f"'free buying signal data', 'free signals delivered daily', "
        f"'free buying signals for your outbound stack' — pick one, keep it tight."
    )

    import urllib.request
    api_key = os.environ.get('DEEPSEEK_API_KEY') or os.environ.get('OPENROUTER_API_KEY') or ''
    base_url = os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com/v1')

    if not api_key:
        return f"hey {first_name}, {hook}?"  # Fallback to template

    body = json.dumps({
        'model': 'deepseek-chat',
        'messages': [{'role': 'user', 'content': prompt}],
        'max_tokens': 120,
        'temperature': 0.7,
    }).encode()

    req = urllib.request.Request(
        base_url + '/chat/completions',
        data=body,
        headers={
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + api_key,
        },
        method='POST',
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
            text = data['choices'][0]['message']['content'].strip()
            text = text.strip('"\'')
            text = text.lower()  # Force lowercase for phone-typing tone
            return text
    except Exception as e:
        print(f"LLM opener failed: {e}")
        return f"hey {first_name}, {hook}?"  # Fallback


def generate_draft(lead_id, stage=None, variant=None, context=None):
    """
    Generate a draft message for a lead at a specific stage.

    Args:
        lead_id: The lead's ID in the DB
        stage: Override stage (default: read from conversation)
        variant: 'A' or 'B' (default: read from conversation)
        context: Dict with additional context for template filling

    Returns: (message_id, draft_text, stage, variant)
    """
    lead = get_lead(lead_id=lead_id)
    if not lead:
        raise ValueError(f"Lead {lead_id} not found")

    conv = get_conversation(lead_id)
    if not conv:
        raise ValueError(f"No active conversation for lead {lead_id}")

    # HARD RULE: never generate drafts for stage 0 (not yet connected)
    if conv['stage'] == 0:
        raise ValueError(f"Cannot generate draft for {lead['full_name']}: stage 0 -- not yet connected")

    if stage is None:
        stage = conv['stage']
    if variant is None:
        variant = conv['opener_variant'] or 'A'

    # Stage 1 (opener) uses LLM -- the template approach produces broken
    # grammar and truncated text. Everything else uses templates.
    if stage == 1:
        draft_text = _generate_opener_with_llm(lead, conv)
        msg_id = queue_draft(conv['id'], stage, draft_text, variant)
        return msg_id, draft_text, stage, variant

    template_data = STAGE_TEMPLATES.get(stage)
    if not template_data:
        raise ValueError(f"Invalid stage: {stage}")

    template = template_data['variants'].get(variant)
    if template is None:
        raise ValueError(f"Invalid variant {variant} for stage {stage}")

    # Build fill values from lead data + context
    fills = {
        'first_name': lead.get('first_name') or 'there',
        'hook': lead.get('personalization_hook') or 'your recent work',
        'specific_detail': (context or {}).get('specific_detail', 'the part about tool complexity'),
        'their_thing': (context or {}).get('their_thing', 'outbound systems'),
        'open_question': (context or {}).get('open_question', "what's been your biggest challenge with outbound lately?"),
        'option_a': (context or {}).get('option_a', 'scaling outbound'),
        'option_b': (context or {}).get('option_b', 'tightening what you have'),
        'current_state': (context or {}).get('current_state', 'your current outbound setup'),
        'situation': (context or {}).get('situation', 'running multiple outreach tools'),
        'solution_area': (context or {}).get('solution_area', 'consolidating the whole stack into one system'),
        'outcome': (context or {}).get('outcome', 'get all that done in one system and cut the tool cost by 80%'),
        'proof_point': PROOF_POINTS[0],
        'time_a': (context or {}).get('time_a', 'Tuesday at 2pm ET'),
        'time_b': (context or {}).get('time_b', 'Thursday at 10am ET'),
        'call_date': (context or {}).get('call_date', 'Tuesday'),
        'resource': (context or {}).get('resource', 'this breakdown of how we handle deliverability'),
        'reminder': (context or {}).get('reminder', "looking forward to it"),
    }

    # Fill template
    try:
        draft_text = template.format(**fills)
    except KeyError:
        draft_text = template
        for k, v in fills.items():
            draft_text = draft_text.replace('{' + k + '}', str(v))

    # Queue the draft
    msg_id = queue_draft(conv['id'], stage, draft_text, variant)

    return msg_id, draft_text, stage, variant


def generate_stage_advance_draft(lead_id, inbound_message=None):
    """
    Generate a draft based on the prospect's reply and stage advancement logic.
    Analyzes the inbound message to determine if stage should advance.

    Returns: (message_id, draft_text, new_stage, variant) or None if no draft needed
    """
    lead = get_lead(lead_id=lead_id)
    conv = get_conversation(lead_id)

    if not lead or not conv:
        return None

    current_stage = conv['stage']

    # If there's an inbound message, analyze it for stage advancement
    if inbound_message:
        msg_lower = inbound_message.lower()

        # Stage 0 -> 1: Connection accepted (any reply means accepted)
        if current_stage == 0:
            new_stage = 1
        # Stage 1 -> 2: Reply with substance (not just "thanks" or "sure")
        elif current_stage == 1 and len(msg_lower) > 20:
            new_stage = 2
        # Stage 2 -> 3: They indicated their focus area
        elif current_stage == 2 and any(w in msg_lower for w in ['focus', 'working on', 'trying', 'building', 'scaling']):
            new_stage = 3
        # Stage 3 -> 4: They named a problem
        elif current_stage == 3 and any(w in msg_lower for w in ['struggle', 'problem', 'issue', 'challenge', 'hard', 'difficult', 'expensive', 'frustrating']):
            new_stage = 4
        # Stage 4 -> 5: They're curious about solutions
        elif current_stage == 4 and any(w in msg_lower for w in ['how', 'what', 'tell me', 'interested', 'curious', 'yes']):
            new_stage = 5
        # Stage 5 -> 6: They confirmed fit
        elif current_stage == 5 and any(w in msg_lower for w in ['yes', 'sure', 'absolutely', 'definitely', 'worth', 'sounds good']):
            new_stage = 6
        # Stage 6 -> 7: They want to book
        elif current_stage == 6 and any(w in msg_lower for w in ["let's do it", 'book', 'schedule', 'when', 'calendar', 'yes']):
            new_stage = 7
        # Stage 7 -> 8: Call booked
        elif current_stage == 7 and any(w in msg_lower for w in ['tuesday', 'thursday', 'works', 'confirmed', 'booked']):
            new_stage = 8
        else:
            new_stage = current_stage  # Stay at current stage
    else:
        # No inbound message -- this is a follow-up at current stage
        new_stage = current_stage

    # Generate draft for the (possibly new) stage
    variant = conv['opener_variant'] or 'A'
    context = {}

    if inbound_message and new_stage > current_stage:
        msg_id, draft_text, _, _ = generate_draft(lead_id, stage=new_stage, variant=variant, context=context)
        return msg_id, draft_text, new_stage, variant
    elif inbound_message and new_stage == current_stage:
        other_variant = 'B' if variant == 'A' else 'A'
        msg_id, draft_text, _, _ = generate_draft(lead_id, stage=current_stage, variant=other_variant, context=context)
        return msg_id, draft_text, current_stage, other_variant
    else:
        msg_id, draft_text, _, _ = generate_draft(lead_id, stage=current_stage, variant=variant, context=context)
        return msg_id, draft_text, current_stage, variant


if __name__ == '__main__':
    from research_lead import research_and_add_lead

    sample = {
        'linkedin_url': 'https://linkedin.com/in/test-draft-user',
        'full_name': 'Jane Smith',
        'title': 'Founder at Growth Agency',
        'company': 'Growth Agency',
        'headline': 'Helping B2B agencies scale outbound with Apollo + Clay',
        'about': 'Running outbound for 15+ agency clients. Struggling with tool sprawl.'
    }

    lead_id, score, criteria, qualifies = research_and_add_lead(sample, source='test')
    print(f'Lead: {sample["full_name"]} (Score: {score}, Qualifies: {qualifies})')

    if qualifies:
        for stage in range(4):
            result = generate_draft(lead_id, stage=stage)
            if result:
                msg_id, draft, s, v = result
                print(f'\nStage {s} (variant {v}):')
                print(f'  {draft}')
