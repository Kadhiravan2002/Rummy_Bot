# Rummy Bot — Card Advisor

A full-stack Flask web app that helps you play Rummy smarter.

## Setup

```bash
cd rummy_bot
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000 in your browser.

## Card Notation

| Card         | Code  |
|--------------|-------|
| Ace of Spades  | AS  |
| 10 of Hearts   | 10H |
| King of Diamonds | KD |
| Jack of Clubs  | JC  |
| Wild / Joker   | JOKER |

Suits: S = Spades, H = Hearts, D = Diamonds, C = Clubs
Ranks: A 2 3 4 5 6 7 8 9 10 J Q K

## Game Flow

1. Enter your 13 cards and click **Deal Me In**
2. When an opponent discards — enter the card and get pick/skip advice
3. If you pick from the discard pile, click **Yes, pick it**
4. If drawing from deck — enter the card in **Drew from Deck**
5. Tap any card in your hand (or type it) to discard it
6. Repeat each turn — the bot continuously updates recommendations

## Card Colour Legend (in hand display)

- 🟢 Green border = part of a complete meld (run or set)
- 🟡 Yellow border = part of a near-meld (2-card partial)
- 🔴 Red border = bot's suggested discard
