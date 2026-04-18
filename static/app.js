/* ═══════════════════════════════════════════════════════════
   RUMMY BOT  —  Frontend JavaScript
   Handles: card input, API calls, UI updates, state tracking
   ═══════════════════════════════════════════════════════════ */

// ─── State ──────────────────────────────────────────────────
const state = {
  hand: [],
  arrangement: [],
  melds: [],
  partials: [],
  deadwood: [],
  bestDiscard: null,
  turn: 0,
  pendingOppCard: null,   // card opponent discarded, awaiting user decision
};

const SUIT_SYMBOLS = { S: '♠', H: '♥', D: '♦', C: '♣' };
const RED_SUITS    = new Set(['H', 'D']);

// ─── DOM Refs ────────────────────────────────────────────────
const setupPanel    = document.getElementById('setup-panel');
const gamePanel     = document.getElementById('game-panel');
const cardBoxes     = document.getElementById('card-boxes');
const bulkInput     = document.getElementById('bulk-input');
const parseBulkBtn  = document.getElementById('parse-bulk-btn');
const startBtn      = document.getElementById('start-btn');
const setupError    = document.getElementById('setup-error');
const handDisplay   = document.getElementById('hand-display');
const adviceList    = document.getElementById('advice-list');
const meldRow       = document.getElementById('meld-row');
const turnNum       = document.getElementById('turn-num');
const dwScore       = document.getElementById('dw-score');
const discardHint   = document.getElementById('discard-hint');
const historyList   = document.getElementById('history-list');

// ─── Build 13 card input boxes ───────────────────────────────
function buildCardBoxes() {
  cardBoxes.innerHTML = '';
  for (let i = 0; i < 13; i++) {
    const inp = document.createElement('input');
    inp.type        = 'text';
    inp.maxLength   = 5;
    inp.placeholder = `#${i + 1}`;
    inp.className   = 'card-box';
    inp.dataset.idx = i;
    inp.addEventListener('input', () => {
      inp.value = inp.value.toUpperCase();
      inp.classList.toggle('filled', inp.value.trim().length > 0);
    });
    // Auto-advance on 2-3 chars
    inp.addEventListener('keyup', (e) => {
      if (e.key === 'Enter' || inp.value.trim().length >= 3) {
        const next = cardBoxes.children[i + 1];
        if (next) next.focus();
      }
    });
    cardBoxes.appendChild(inp);
  }
}

// ─── Stepper controls ────────────────────────────────────────
function makeStepper(minusId, plusId, valId, hiddenId, min = 2, max = 8) {
  let val = parseInt(document.getElementById(hiddenId).value);
  const valEl   = document.getElementById(valId);
  const hiddenEl = document.getElementById(hiddenId);
  document.getElementById(minusId).addEventListener('click', () => {
    if (val > min) { val--; valEl.textContent = val; hiddenEl.value = val; }
  });
  document.getElementById(plusId).addEventListener('click', () => {
    if (val < max) { val++; valEl.textContent = val; hiddenEl.value = val; }
  });
}

// ─── Bulk parse ──────────────────────────────────────────────
parseBulkBtn.addEventListener('click', () => {
  const tokens = bulkInput.value.trim().split(/[\s,]+/).filter(Boolean);
  const boxes = cardBoxes.querySelectorAll('.card-box');
  tokens.slice(0, 13).forEach((t, i) => {
    if (boxes[i]) {
      boxes[i].value = t.toUpperCase();
      boxes[i].classList.add('filled');
    }
  });
});

// ─── Collect cards from boxes ────────────────────────────────
function collectCards() {
  const boxes = cardBoxes.querySelectorAll('.card-box');
  return Array.from(boxes).map(b => b.value.trim()).filter(Boolean);
}

// ─── API helper ──────────────────────────────────────────────
async function api(path, body = null) {
  const opts = { headers: { 'Content-Type': 'application/json' } };
  if (body !== null) {
    opts.method = 'POST';
    opts.body   = JSON.stringify(body);
  } else {
    opts.method = 'GET';
  }
  const res  = await fetch(path, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Server error');
  return data;
}

// ─── Start game ──────────────────────────────────────────────
startBtn.addEventListener('click', async () => {
  hideError();
  const cards = collectCards();
  const num_players = parseInt(document.getElementById('num-players').value);
  const num_decks   = parseInt(document.getElementById('num-decks').value);

  if (cards.length !== 13) {
    showError(`Please enter all 13 cards. You've entered ${cards.length}.`);
    return;
  }

  try {
    const data = await api('/api/new_game', { cards, num_players, num_decks });
    applyGameData(data);
    switchToGame(data.num_players, data.num_decks);
    logEvent('🎮 Game started');
  } catch (err) {
    showError(err.message);
  }
});

// ─── Switch panels ───────────────────────────────────────────
function switchToGame(players, decks) {
  setupPanel.classList.remove('active');
  setupPanel.classList.add('hidden');
  gamePanel.classList.remove('hidden');
  gamePanel.classList.add('active');
  document.getElementById('gp-players').textContent = players;
  document.getElementById('gp-decks').textContent   = decks;
}

document.getElementById('new-game-btn').addEventListener('click', () => {
  if (confirm('Start a fresh game? Current hand will be lost.')) {
    gamePanel.classList.remove('active');
    gamePanel.classList.add('hidden');
    setupPanel.classList.remove('hidden');
    setupPanel.classList.add('active');
    buildCardBoxes();
  }
});

// ─── Apply server response to UI ─────────────────────────────
function applyGameData(data) {
  const a = data.analysis;
  state.hand        = data.hand || state.hand;
  state.arrangement = a.arrangement || state.hand;
  state.melds       = a.melds       || [];
  state.partials    = a.partial_melds || [];
  state.deadwood    = a.deadwood    || [];
  state.bestDiscard = a.best_discard;
  state.turn        = data.turn !== undefined ? data.turn : state.turn;

  renderHand();
  renderAdvice(a.advice || []);
  renderMelds();
  turnNum.textContent = state.turn + 1;

  const dw = a.deadwood_score ?? '—';
  dwScore.textContent = dw;
  dwScore.className   = 'tb-value' + (dw !== '—' && dw > 20 ? ' red' : '');

  if (state.bestDiscard) {
    discardHint.textContent = `Bot suggests: discard ${state.bestDiscard}`;
  }
}

// ─── Render hand chips ───────────────────────────────────────
function renderHand() {
  handDisplay.innerHTML = '';

  const meldFlat    = new Set(state.melds.flat());
  const partialFlat = new Set(state.partials.flatMap(p => p.cards));

  state.arrangement.forEach(cardStr => {
    const chip = makeChip(cardStr, {
      inMeld:    meldFlat.has(cardStr),
      inPartial: partialFlat.has(cardStr) && !meldFlat.has(cardStr),
      isDiscard: cardStr === state.bestDiscard,
    });
    // Clicking a card fills the discard input
    chip.addEventListener('click', () => {
      document.getElementById('discard-input').value = cardStr;
    });
    handDisplay.appendChild(chip);
  });
}

function makeChip(cardStr, flags = {}) {
  const chip = document.createElement('div');
  chip.className = 'card-chip';
  if (flags.inMeld)    chip.classList.add('in-meld');
  if (flags.inPartial) chip.classList.add('in-partial');
  if (flags.isDiscard) chip.classList.add('is-discard');

  if (cardStr === 'JOKER') {
    chip.classList.add('joker-card');
    chip.innerHTML = `<span class="chip-rank joker-c">★</span><span class="chip-suit joker-c">JKRR</span>`;
    return chip;
  }

  const suit = cardStr.slice(-1);
  const rank = cardStr.slice(0, -1);
  const col  = RED_SUITS.has(suit) ? 'red' : 'black';
  const sym  = SUIT_SYMBOLS[suit] || suit;

  chip.innerHTML = `
    <span class="chip-rank ${col}">${rank}</span>
    <span class="chip-suit ${col}">${sym}</span>`;
  return chip;
}

// ─── Render advice ───────────────────────────────────────────
function renderAdvice(lines) {
  adviceList.innerHTML = '';
  lines.forEach(line => {
    const li = document.createElement('li');
    li.textContent = line;
    adviceList.appendChild(li);
  });
}

// ─── Render melds + partials ─────────────────────────────────
function renderMelds() {
  meldRow.innerHTML = '';

  state.melds.forEach((meld, i) => {
    const grp = document.createElement('div');
    grp.className = 'meld-group';
    const lbl = document.createElement('div');
    lbl.className = 'meld-label full';
    lbl.textContent = `Meld ${i + 1}`;
    const chips = document.createElement('div');
    chips.className = 'meld-cards';
    meld.forEach(c => chips.appendChild(makeChip(c, { inMeld: true })));
    grp.appendChild(lbl);
    grp.appendChild(chips);
    meldRow.appendChild(grp);
  });

  state.partials.forEach((pm) => {
    const grp = document.createElement('div');
    grp.className = 'meld-group';
    const lbl = document.createElement('div');
    lbl.className = 'meld-label part';
    lbl.textContent = pm.type === 'near-run' ? '≈ Run' : '≈ Set';
    const chips = document.createElement('div');
    chips.className = 'meld-cards';
    pm.cards.forEach(c => chips.appendChild(makeChip(c, { inPartial: true })));
    grp.appendChild(lbl);
    grp.appendChild(chips);
    meldRow.appendChild(grp);
  });
}

// ─── Opponent discard advice ──────────────────────────────────
document.getElementById('check-opp-btn').addEventListener('click', async () => {
  const cardVal = document.getElementById('opp-card-input').value.trim().toUpperCase();
  if (!cardVal) return;
  try {
    const data = await api('/api/opponent_discard', { card: cardVal });
    state.pendingOppCard = cardVal;

    const resultEl = document.getElementById('opp-result');
    resultEl.textContent = data.reason;
    resultEl.classList.remove('hidden');

    const subBtns = document.getElementById('opp-sub-btns');
    subBtns.classList.remove('hidden');

    logEvent(`Opp discarded ${cardVal} — ${data.should_pick ? 'pick advised' : 'skip advised'}`);
  } catch (err) {
    alert(err.message);
  }
});

// Pick the opponent's discard
document.getElementById('pick-discard-btn').addEventListener('click', async () => {
  if (!state.pendingOppCard) return;
  try {
    const data = await api('/api/pick_discard', { card: state.pendingOppCard });
    applyGameData(data);
    logEvent(`Picked ${state.pendingOppCard} from discard pile`);
    resetOppPanel();
  } catch (err) { alert(err.message); }
});

// Skip the opponent's discard
document.getElementById('skip-discard-btn').addEventListener('click', () => {
  logEvent(`Skipped ${state.pendingOppCard} — drawing from deck`);
  resetOppPanel();
});

function resetOppPanel() {
  document.getElementById('opp-card-input').value = '';
  document.getElementById('opp-result').classList.add('hidden');
  document.getElementById('opp-sub-btns').classList.add('hidden');
  state.pendingOppCard = null;
}

// ─── Draw from deck ───────────────────────────────────────────
document.getElementById('draw-deck-btn').addEventListener('click', async () => {
  const cardVal = document.getElementById('deck-card-input').value.trim().toUpperCase();
  if (!cardVal) return;
  try {
    const data = await api('/api/draw_deck', { card: cardVal });
    applyGameData(data);
    logEvent(`Drew ${cardVal} from deck`);
    document.getElementById('deck-card-input').value = '';
  } catch (err) { alert(err.message); }
});

// ─── Discard from hand ────────────────────────────────────────
document.getElementById('discard-btn').addEventListener('click', async () => {
  const cardVal = document.getElementById('discard-input').value.trim().toUpperCase();
  if (!cardVal) return;
  try {
    const data = await api('/api/discard', { card: cardVal });
    applyGameData(data);
    logEvent(`Discarded ${cardVal}`);
    document.getElementById('discard-input').value = '';
    discardHint.textContent = '';
  } catch (err) { alert(err.message); }
});

// ─── History log ──────────────────────────────────────────────
function logEvent(msg) {
  const li = document.createElement('li');
  const now = new Date();
  li.textContent = `[${now.toLocaleTimeString()}] ${msg}`;
  historyList.prepend(li);
}

// ─── Error helpers ────────────────────────────────────────────
function showError(msg) {
  setupError.textContent = msg;
  setupError.classList.remove('hidden');
}

function hideError() {
  setupError.textContent = '';
  setupError.classList.add('hidden');
}

// ─── Init ─────────────────────────────────────────────────────
buildCardBoxes();
makeStepper('players-minus', 'players-plus', 'players-val', 'num-players', 2, 8);
makeStepper('decks-minus',   'decks-plus',   'decks-val',   'num-decks',   1, 4);
