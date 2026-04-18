from flask import Flask, request, jsonify, render_template
import itertools
from collections import defaultdict

app = Flask(__name__)

# ── Card Representation ────────────────────────────────────────────────────────

SUITS = ['S', 'H', 'D', 'C']       # Spades, Hearts, Diamonds, Clubs
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
RANK_ORDER = {r: i for i, r in enumerate(RANKS)}
RANK_VALUES = {'A': 1, '2': 2, '3': 3, '4': 4, '5': 5,
               '6': 6, '7': 7, '8': 8, '9': 9, '10': 10,
               'J': 10, 'Q': 10, 'K': 10}
JOKER = 'JOKER'

# Game state stored in memory (single-session for simplicity)
game_state = {}


def reset_state():
    return {
        'hand': [],
        'discard_pile': [],
        'drawn_this_turn': None,
        'num_players': 2,
        'num_decks': 1,
        'turn': 0,
        'history': [],
    }


def parse_card(token: str):
    """Parse a card string like 'AS', '10H', 'KD', 'JOKER' into (rank, suit)."""
    token = token.strip().upper()
    if token in ('JOKER', 'JKR', 'W', 'WILD'):
        return (JOKER, JOKER)
    if len(token) < 2:
        return None
    # suit is last character
    suit = token[-1]
    rank = token[:-1]
    if suit not in SUITS or rank not in RANK_ORDER:
        return None
    return (rank, suit)


def card_str(card):
    if card[0] == JOKER:
        return 'JOKER'
    return f"{card[0]}{card[1]}"


def card_value(card):
    if card[0] == JOKER:
        return 0
    return RANK_VALUES[card[0]]


# ── Meld Detection ─────────────────────────────────────────────────────────────

def is_set(cards):
    """3-4 cards of same rank, different suits (jokers fill gaps)."""
    jokers = [c for c in cards if c[0] == JOKER]
    real = [c for c in cards if c[0] != JOKER]
    if not real:
        return False
    ranks = set(c[0] for c in real)
    suits = [c[1] for c in real]
    if len(ranks) != 1:
        return False
    # check no duplicate suits
    if len(suits) != len(set(suits)):
        return False
    needed = 3 - len(real) if len(cards) == 3 else 4 - len(real)
    return len(jokers) >= needed and 3 <= len(cards) <= 4


def is_run(cards):
    """3+ consecutive ranks of same suit (jokers fill gaps)."""
    jokers = [c for c in cards if c[0] == JOKER]
    real = sorted([c for c in cards if c[0] != JOKER],
                  key=lambda c: RANK_ORDER[c[0]])
    if not real:
        return False
    suits = set(c[1] for c in real)
    if len(suits) != 1:
        return False
    # check consecutive with jokers filling
    if len(real) == 1:
        return len(jokers) >= 2
    indices = [RANK_ORDER[c[0]] for c in real]
    gaps = sum(indices[i+1] - indices[i] - 1 for i in range(len(indices)-1))
    # also no duplicate ranks
    if len(set(indices)) != len(indices):
        return False
    return gaps <= len(jokers) and len(cards) >= 3


def find_all_melds(hand):
    """Find all valid melds (runs/sets) in hand."""
    melds = []
    for size in [3, 4]:
        for combo in itertools.combinations(hand, size):
            if is_run(list(combo)) or is_set(list(combo)):
                melds.append(list(combo))
    return melds


def score_deadwood(cards):
    """Sum of unmelded card values."""
    return sum(card_value(c) for c in cards)


# ── Hand Analysis Engine ───────────────────────────────────────────────────────

def analyze_hand(hand):
    """
    Returns a dict with:
      - melds: confirmed melds
      - partial_melds: partial (2-card near-melds)
      - deadwood: unmelded cards
      - deadwood_score: sum of deadwood values
      - best_discard: recommended card to discard
      - arrangement: suggested ordering of hand
      - advice: textual advice
    """
    if not hand:
        return {}

    jokers = [c for c in hand if c[0] == JOKER]
    non_jokers = [c for c in hand if c[0] != JOKER]

    best_result = None
    best_score = 9999

    # Try all subsets of hand as potential meld groups
    # Use greedy best-first: try to maximize melds
    all_melds = find_all_melds(hand)

    # Try combinations of non-overlapping melds
    def get_best_meld_combo(melds, hand):
        best = ([], list(hand))
        best_dw = score_deadwood(hand)

        def backtrack(idx, used_cards, chosen_melds):
            nonlocal best, best_dw
            dw = [c for c in hand if c not in used_cards]
            dw_score = score_deadwood(dw)
            if dw_score < best_dw:
                best_dw = dw_score
                best = (list(chosen_melds), dw)
            if idx >= len(melds):
                return
            for i in range(idx, len(melds)):
                meld = melds[i]
                if all(c not in used_cards for c in meld):
                    backtrack(i+1,
                              used_cards + meld,
                              chosen_melds + [meld])
            backtrack(idx+1, used_cards, chosen_melds)

        backtrack(0, [], [])
        return best

    chosen_melds, deadwood = get_best_meld_combo(all_melds, hand)

    # Find partial melds (2-card near-melds) in deadwood
    partial_melds = []
    for combo in itertools.combinations(deadwood, 2):
        c1, c2 = combo
        # Same rank different suit → near-set
        if c1[0] != JOKER and c2[0] != JOKER:
            if c1[0] == c2[0] and c1[1] != c2[1]:
                partial_melds.append(('near-set', list(combo)))
                continue
            # Same suit consecutive → near-run
            if c1[1] == c2[1]:
                diff = abs(RANK_ORDER[c1[0]] - RANK_ORDER[c2[0]])
                if diff == 1 or diff == 2:
                    partial_melds.append(('near-run', list(combo)))

    # Determine best discard
    best_discard = recommend_discard(deadwood, partial_melds, jokers)

    # Arrange hand: melds first, then partial melds, then deadwood sorted desc value
    arrangement = []
    for meld in chosen_melds:
        arrangement.extend(meld)
    partial_cards = []
    for _, pc in partial_melds:
        for c in pc:
            if c not in arrangement:
                partial_cards.append(c)
    arrangement.extend(partial_cards)
    for c in sorted(deadwood, key=lambda x: -card_value(x)):
        if c not in arrangement:
            arrangement.append(c)

    # Convert partial_melds tuples to dicts for build_advice
    partial_dicts = [{'type': t, 'cards': m} for t, m in partial_melds]
    advice_lines = build_advice(chosen_melds, partial_dicts, deadwood,
                                best_discard, hand)

    return {
        'melds': [[card_str(c) for c in m] for m in chosen_melds],
        'partial_melds': [{'type': t, 'cards': [card_str(c) for c in m]}
                          for t, m in partial_melds],
        'deadwood': [card_str(c) for c in deadwood],
        'deadwood_score': score_deadwood(deadwood),
        'best_discard': card_str(best_discard) if best_discard else None,
        'arrangement': [card_str(c) for c in arrangement],
        'advice': advice_lines,
    }


def recommend_discard(deadwood, partial_melds, jokers):
    """Pick the highest-value card not part of any partial meld."""
    if not deadwood:
        return None
    partial_cards = set()
    for _, pc in partial_melds:
        for c in pc:
            partial_cards.add(card_str(c))

    # Never discard a joker if possible
    joker_strs = {card_str(j) for j in jokers}

    candidates = [c for c in deadwood
                  if card_str(c) not in partial_cards
                  and card_str(c) not in joker_strs]
    if not candidates:
        # All are partial — discard highest value non-joker
        candidates = [c for c in deadwood if card_str(c) not in joker_strs]
    if not candidates:
        candidates = deadwood

    return max(candidates, key=lambda c: card_value(c))


def should_pick_discard(hand, discard_card):
    """
    Decide if picking the opponent's discard improves the hand.
    Returns (bool, reason).
    """
    parsed = parse_card(discard_card)
    if not parsed:
        return False, "Invalid card."

    # Analyse current hand
    current = analyze_hand(hand)
    current_dw = current.get('deadwood_score', 9999)

    # Simulate picking discard and removing best discard from new hand
    new_hand = hand + [parsed]
    new_analysis = analyze_hand(new_hand)
    new_dw_score = new_analysis.get('deadwood_score', 9999)
    new_discard = new_analysis.get('best_discard')

    # If the card joins a meld directly
    for meld in new_analysis.get('melds', []):
        if discard_card.upper() in [c.upper() for c in meld]:
            return True, (f"✅ Pick it! {discard_card} completes a meld "
                          f"({', '.join(meld)}). "
                          f"Deadwood drops from {current_dw} → {new_dw_score - RANK_VALUES.get(new_discard, 0) if new_discard else new_dw_score}.")

    # If the card joins a partial meld
    for pm in new_analysis.get('partial_melds', []):
        if discard_card.upper() in [c.upper() for c in pm['cards']]:
            return True, (f"👍 Consider picking {discard_card} — it pairs with "
                          f"{', '.join(pm['cards'])} for a near-{pm['type']}. "
                          f"Drop {new_discard} instead.")

    # General deadwood comparison
    simulated_dw = new_dw_score - (RANK_VALUES.get(new_discard[:len(new_discard)-1], 0)
                                    if new_discard and new_discard != 'JOKER' else 0)
    if simulated_dw < current_dw - 2:
        return True, (f"👍 Picking {discard_card} reduces deadwood. "
                      f"Discard {new_discard} after picking.")

    return False, (f"❌ Skip {discard_card} — it doesn't improve your hand. "
                   f"Draw from deck instead.")


def build_advice(melds, partial_melds, deadwood, best_discard, hand):
    lines = []
    n_melds = len(melds)
    n_cards = len(hand)

    if n_melds == 0:
        lines.append("🃏 No complete melds yet. Focus on building runs or sets.")
    elif n_melds == 1:
        lines.append(f"✅ You have 1 meld: {', '.join([card_str(c) for m in melds for c in m])}.")
    else:
        lines.append(f"✅ You have {n_melds} melds locked in — great position!")

    if partial_melds:
        near = [f"{pm['type']} ({', '.join(card_str(c) if isinstance(c,tuple) else c for c in pm['cards'])})" for pm in partial_melds[:3]]
        lines.append(f"🔶 Near-melds: {'; '.join(near)}. Prioritise completing these.")

    if best_discard:
        lines.append(f"🗑️ Recommended discard: {card_str(best_discard)} "
                     f"(value {card_value(best_discard)}, not part of any meld).")

    dw_score = score_deadwood(deadwood)
    if dw_score == 0:
        lines.append("🏆 Zero deadwood — you may be ready to declare!")
    elif dw_score <= 10:
        lines.append(f"💡 Low deadwood ({dw_score} pts). You're close — one more meld could win!")
    else:
        lines.append(f"⚠️ Deadwood score: {dw_score} pts. Keep working to reduce it.")

    return lines


# ── Flask Routes ───────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/new_game', methods=['POST'])
def new_game():
    global game_state
    data = request.json
    game_state = reset_state()
    game_state['num_players'] = int(data.get('num_players', 2))
    game_state['num_decks'] = int(data.get('num_decks', 1))

    raw_cards = data.get('cards', [])
    parsed = []
    errors = []
    for token in raw_cards:
        c = parse_card(token)
        if c:
            parsed.append(c)
        else:
            errors.append(token)

    if len(parsed) != 13:
        return jsonify({'error': f'Expected 13 valid cards, got {len(parsed)}. '
                                  f'Unrecognised: {errors}'}), 400

    game_state['hand'] = parsed
    analysis = analyze_hand(game_state['hand'])
    game_state['history'].append({'event': 'game_started',
                                  'hand': [card_str(c) for c in parsed]})
    return jsonify({
        'status': 'ok',
        'hand': [card_str(c) for c in game_state['hand']],
        'analysis': analysis,
        'num_players': game_state['num_players'],
        'num_decks': game_state['num_decks'],
    })


@app.route('/api/draw_deck', methods=['POST'])
def draw_deck():
    """User drew a card from the deck."""
    data = request.json
    token = data.get('card', '')
    card = parse_card(token)
    if not card:
        return jsonify({'error': f'Could not parse card: {token}'}), 400

    game_state['hand'].append(card)
    game_state['drawn_this_turn'] = card
    analysis = analyze_hand(game_state['hand'])
    game_state['history'].append({'event': 'drew_from_deck', 'card': card_str(card)})

    # Advice specific to new draw
    advice = list(analysis['advice'])
    advice.insert(0, f"🂠 Drew {card_str(card)} from deck. Now discard {analysis['best_discard']}.")

    return jsonify({
        'hand': [card_str(c) for c in game_state['hand']],
        'analysis': {**analysis, 'advice': advice},
    })


@app.route('/api/opponent_discard', methods=['POST'])
def opponent_discard():
    """Opponent just discarded a card — should we pick it?"""
    data = request.json
    token = data.get('card', '')
    pick, reason = should_pick_discard(game_state['hand'], token)
    game_state['history'].append({'event': 'opponent_discarded',
                                  'card': token, 'pick': pick})
    return jsonify({
        'card': token.upper(),
        'should_pick': pick,
        'reason': reason,
    })


@app.route('/api/pick_discard', methods=['POST'])
def pick_discard():
    """User decided to pick opponent's discard."""
    data = request.json
    token = data.get('card', '')
    card = parse_card(token)
    if not card:
        return jsonify({'error': f'Could not parse: {token}'}), 400

    game_state['hand'].append(card)
    game_state['drawn_this_turn'] = card
    analysis = analyze_hand(game_state['hand'])
    game_state['history'].append({'event': 'picked_discard', 'card': card_str(card)})

    advice = list(analysis['advice'])
    advice.insert(0, f"♻️ Picked {card_str(card)} from discard pile. Now discard {analysis['best_discard']}.")

    return jsonify({
        'hand': [card_str(c) for c in game_state['hand']],
        'analysis': {**analysis, 'advice': advice},
    })


@app.route('/api/discard', methods=['POST'])
def discard_card():
    """User discards a card from their hand."""
    data = request.json
    token = data.get('card', '')
    card = parse_card(token)
    if not card:
        return jsonify({'error': f'Could not parse: {token}'}), 400

    if card not in game_state['hand']:
        return jsonify({'error': f'{card_str(card)} not in your hand.'}), 400

    game_state['hand'].remove(card)
    game_state['discard_pile'].append(card)
    game_state['drawn_this_turn'] = None
    game_state['turn'] += 1
    analysis = analyze_hand(game_state['hand'])
    game_state['history'].append({'event': 'discarded', 'card': card_str(card)})

    advice = list(analysis['advice'])
    advice.insert(0, f"✅ Discarded {card_str(card)}. Awaiting opponent's move.")

    return jsonify({
        'hand': [card_str(c) for c in game_state['hand']],
        'analysis': {**analysis, 'advice': advice},
        'turn': game_state['turn'],
    })


@app.route('/api/state', methods=['GET'])
def get_state():
    if not game_state or not game_state.get('hand'):
        return jsonify({'error': 'No active game.'}), 400
    analysis = analyze_hand(game_state['hand'])
    return jsonify({
        'hand': [card_str(c) for c in game_state['hand']],
        'analysis': analysis,
        'turn': game_state.get('turn', 0),
        'num_players': game_state.get('num_players', 2),
        'num_decks': game_state.get('num_decks', 1),
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000)
