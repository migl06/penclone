"""English candidate sentences for sample sheet v2 and greedy selection by coverage (same method as sentences_de.py).

All sentences were written for penclone (no third-party text, so no licence issue). They fit on one line of a sample sheet
(<= 66 characters). Selection follows Haines et al. 2016: choose source text by the letter and letter-pair frequency of what
will be written later.

Evidence for the targets (docs/research.md): Norvig, "English Letter Frequency Counts: Mayzner Revisited or ETAOIN SRHLDCU",
counts the letters of the Google Books Ngrams (English version 20120701; words with at least 100,000 mentions, letters A-Z
only). It gives the letter order e t a o i n s r h l d c u m f p g w y b v k x j q z and a table of the 50 most frequent
bigrams. FREQ, LESS_FREQ and the first 30 PAIRS (th ... le) are taken from that page. The page has no table of three-letter
sequences: ing, the, and, ion, ght and wh, the number of variants per character, and the targets for capitals, digits and
punctuation are assumptions, not measurements.
Apostrophes and straight quotes are written as one plain mark each: handwriting does not distinguish ' from the typographic
’, and penclone draws ’ and ‘ with the glyph of ' (engine/glyphs.js).
"""
import re
from collections import Counter

POOL = """
The quick brown fox jumps over the lazy dog near the old barn.
Pack my box with five dozen liquor jugs before the sun goes down.
How vexingly quick daft zebras jump over the wide river!
Sixty zippers were quickly picked from the woven jute bag.
The train to London leaves at 7:45 from platform 12.
"Are you coming tonight?" asked Ben. "Yes, of course!"
In 2026 a loaf of bread costs about $2.50 (it was $1.20 once).
The exam starts on 15/12 and lasts exactly 90 minutes.
Which tasks do I still have to finish before Friday?
Behind the house grows an old apple tree with sweet fruit.
Every student writes the answer carefully in the notebook.
The key is under the grey stone next to the front door.
A narrow path leads through the woods down to the lake.
First we read the text, then we answer the questions.
A small bird sits on the branch and sings a song.
After the rain the air smells of earth and fresh grass.
We are going to cycle over the bridge the day after tomorrow.
Please open the window, it is very warm in here.
Protecting data is especially important these days.
Without a strong password no account stays safe for long.
Confidentiality, integrity and availability are the goals.
An attacker tries to exploit weaknesses in the system.
Encryption makes messages unreadable for strangers.
He who laughs last laughs best, or so they say.
The weather is nice today, but tomorrow it will rain.
Have you read the letter yet? It is on the table.
Before dinner we always wash our hands thoroughly.
The dog barks loudly because the postman is at the gate.
In winter we like to sit by the warm stove and drink tea.
Peter and Paula are packing twenty parcels for the trip.
Every July Jonas travels to the sea with his parents.
Cats sleep a lot, while zebras hardly ever do.
Yesterday we cycled 48 kilometres and took 3 breaks.
The answer to exercise 9 is on page 67 (see appendix).
The sum of 5 + 8 = 13, and 20% of that is 2.6.
Please send me the file back by 6 o'clock at the latest.
Our neighbours have a big garden with lots of flowers.
Tim buys bread, cheese, apples and a bar of chocolate.
Careful! The road is icy, so please drive slowly.
Why is the sky blue and the grass green?
At the end of the day we are all tired, but happy.
A square has four equal sides and four right angles.
A number is divisible by 3 if its digit sum is.
Xavier shows Yvonne the new room on the second floor.
Quality comes from patience, practice and good planning.
I write by hand because it is calm and pleasant.
The teacher explains the rule once more on the board.
I study for an hour every day to prepare for the test.
For breakfast there is muesli, yoghurt and fresh fruit.
Time flies when you are doing something you enjoy.
Thank you very much for your message; I will reply tomorrow.
That's what I told them, but they didn't believe it.
It's late, and we haven't eaten anything since noon.
She said she'd call, but I doubt that she will.
You're right, they're ready, and we'll be there soon.
Whether the weather is cold or hot, they walk through the city.
The thin thief thought through three thousand things.
Nothing in the world is quite as strong as a kind word.
Going home, we were thinking about the evening ahead.
The children were singing and dancing in the morning light.
We could hear the waves breaking on the rocks below.
Mixing red and blue makes purple; mixing red and yellow, orange.
Jack's brother joined the quiz team and won a prize.
Max fixed the bike, then packed a lunch and left at noon.
Where were you when the lights went out? - At home.
A kind of magic: seven tiny elves quietly weave a golden quilt.
The old man gladly handed over the last of his bread.
Many people prefer to write their shopping lists by hand.
Beautiful weather brings everyone outside, young and old.
Under a bright sky they had a long talk about their plans.
Oh, what a wonderful afternoon it has been for all of us!
Questions? Ask now; later the office will be closed.
Bring a pen, some paper, a ruler (30 cm) and a glue stick.
Wednesday, Thursday and Saturday are the busiest days.
Bob, Greg and Vivian found the hidden path by the creek.
Dr. Dale Kerr lives in Nevada; Oscar, Uma and Zoe live nearby.
Rita, Dan and Kim: meet Lena, Victor, Xena and Zack at 4:30.
Ordering 4 + 4 = 8 apples costs $8.40; 9 pears cost $7.90.
Save 25% today: 8/9 of the stock is half-price, 7/8 is not.
A 50% discount - that's 30/60 - plus a 10% bonus = a bargain.
Over 40 users (about 75%) chose option 9/10: a well-known fix.
Up-to-date, well-known, state-of-the-art: three compound words.
Unless Rory helps, Nora and Leo, Dina and Ken will be late.
Visit Oslo, Vienna, Lisbon or Dublin, not Zurich - and Rome!
Two and two make four: 2 + 2 = 4, and 3 + 3 = 6.
Uncle Dave's 3-day trip: 4 stops, 7 hotels, 8 meals, 9 photos.
""".strip().splitlines()

# Further sentences for the guided sheets (guided_sheet.py, #64), kept apart from POOL so that the first sheet stays the same.
# Natural sentences with capitals at word starts, rare letters, and digits, punctuation and brackets in context.
# The mail domains and the 555-01xx telephone numbers are reserved for examples.
MORE = """
Anna and Clara play the cello on Sunday, Emil plays the oboe.
Quentin asked Queenie whether the quiz was quite fair.
Xavier and Xena took a taxi to the exhibition in Exeter.
Zoe and Zack zipped up their jackets at the zoo in Zurich.
Yusuf and Yvonne sailed a yellow yacht to New York.
Uncle Umar and Aunt Ursula moved from Utah to Uganda.
Jack, Julia and Jim enjoy jazz in January and June.
Victor and Vera visited a very old village in Vermont.
Kate and Kevin keep a kayak near the lake in Kenya.
Oliver and Olga often order olives and onions in Oslo.
Fiona and Fred found a fine flat in Florence on Friday.
Grandma Grace grows green grapes in her garden in Georgia.
Isaac and Iris are from Iceland, Ian is from Ireland.
Laura and Leo left London late and landed in Lisbon.
Nina and Noah never miss the news on a November night.
Hannah and Henry hope to hike in the Highlands with Hugo.
Rachel and Ravi read about Rome on the river bank.
Peter and Priya paint the porch in Portland every spring.
Diana and David dance in Dublin until the doors close.
Emma and Eric eat eggs on toast at eight every Easter.
Betty and Bill bake bread and brownies for Boston Bakery.
Martha and Max met in Madrid at a market on Monday.
Simon and Sarah sell silk scarves in a shop in Seattle.
Tom and Tina take the tram to the theatre on Tuesday.
Walter and Wendy walk to work in Wales on Wednesday.
Charlie and Chloe chose a cheap chair in Chicago.
Queen Street is quiet, but Quarry Road is quite busy.
Quebec is colder than Queensland, even in the spring.
Xander sent a fax from Xi'an, then a text from Mexico.
Zebras and zebus graze near the Zambezi in Zambia.
Kim's keys were in the kitchen, next to Karl's jacket.
Yes, you may join us; just bring a jumper and your ticket.
Jars of juice and jam are just behind the yoghurt.
The expert will examine the next six boxes of wax.
Six foxes relax next to an old saxophone, how odd!
A lazy lizard dozed in the hazy sun by the frozen pizza.
The puzzle about a dozen wizards amazed the lazy boys.
The queue for the aquarium was quite long but quick.
A quarter of the liquid is equal to a quart, I think.
"Where is Zoe?" asked Vic. "Out in the yard!" said Una.
"Good morning!" said the guide. "Is everyone here?"
The words "quiz" and "jazz" score well in the game.
The laptop has a 15" screen, the old one only had 13".
Write to info@example.com or to help@example.org today.
Is it kim@example.net or karl@example.net? Ask Judy.
My new address is jo@example.com, not joe@example.com.
Vogel & Quinn, Hill & Sons and Young & Co. build boats.
Rock & Pop is on the ground floor, Jazz & Blues upstairs.
Fish & Chips costs $9.80, Mac & Cheese only $7.60.
The tickets are $18 each, or $64 for a family of 4.
The coat was $95, but with 30% off it is only $66.50.
Prices rose by 4% in May, 7% in June and 8% in July.
About 60% of the girls and 59% of the boys walk to school.
If x + y = 10 and x = 3, then y = 7.
The bill: $6 + $8 = $14, plus a tip of $2 = $16.
My sums: 9 + 7 = 16, 8 + 5 = 13 and 6 + 4 = 10.
The bus leaves at 6:38 (stop 9) and arrives at 7:54.
Kick-off is at 19:45 on 08/07/2026; gates open at 17:30.
The office is open 8:30-16:00 (Mon/Tue) and 9-13 (Wed/Thu).
The next meeting (24/09) starts at 10:15; please be on time.
Her birthday is on 27 October 1985, his on 30 March 1978.
Call 555-0164 before noon or 555-0187 after 6 o'clock.
Read chapter 7 (pages 83-96); then answer questions 4/5.
Stop! Wait! Nobody is allowed to go in there yet!
Who is coming? When do we start? And what shall we eat?
Bring three things: a map, a warm coat and good shoes.
One thing is clear: no pain, no gain; everyone knows that.
It's Jo's turn, isn't it? No, it's Zack's or Vicky's.
Dr. Young and Prof. King teach in Oxford and Cambridge.
We had hoped that they would be at home by the evening.
When she came out of the house, it was dark and very still.
I know that he works from early morning until late at night.
From here you can see the hills and the whole of the bay.
It was not what I had wished for, but it was good enough.
They have been waiting for the answer for more than a week.
You could have told me that there was no milk in the fridge.
My family and my friends came by to help with the move.
""".strip().splitlines()

# Targets per character. The letter groups follow the order measured by Norvig (e t a o i n s r h l d c u | m f p g w y b |
# v k x j q z); how many variants each group gets is an assumption, like the German ones (docs/rules.md): frequent
# lower-case letters 8x, others fewer.
FREQ = 'etaoinsrhldcu'
LESS_FREQ = 'mfpgwyb'
# The 30 most frequent bigrams in Norvig's table, in his order, then triples and wh as assumptions.
PAIRS = ['th', 'he', 'in', 'er', 'an', 're', 'on', 'at', 'en', 'nd', 'ti', 'es', 'or', 'te', 'of', 'ed', 'is', 'it',
         'al', 'ar', 'st', 'to', 'nt', 'ng', 'se', 'ha', 'as', 'ou', 'io', 'le',
         'ing', 'the', 'and', 'ion', 'ght', 'wh']
# Frequent function words; guided sheets prefer sentences that hold them (a choice, not a measured list).
WORDS = ['the', 'of', 'and', 'to', 'a', 'in', 'is', 'that', 'for', 'it', 'was', 'on', 'with', 'as', 'be', 'at', 'by', 'he']


def targets():
    t = {}
    for c in FREQ:
        t[c] = 8
    for c in LESS_FREQ:
        t[c] = 6
    for c in 'vkjxqz':
        t[c] = 3
    for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        t[c] = 3 if c in 'ITAWHBCMSOPDFN' else 2
    for c in '0123456789':
        t[c] = 3
    for c in '.,;:!?-()/%$+="\'':
        t[c] = 3
    for p in PAIRS:
        t[p] = 3
    return t


def count(sentence):
    """Counter of characters and target pairs in one sentence."""
    c = Counter(ch for ch in sentence if not ch.isspace())
    for p in PAIRS:
        c[p] = len(re.findall('(?=' + p + ')', sentence))
    return c


def select(pool=POOL, lines=48, max_len=66):
    """Greedy selection: each step takes the sentence with the best gain per character, until lines is reached or nothing gains."""
    need = targets()
    chosen, have = [], Counter()
    cand = [s for s in pool if len(s) <= max_len]
    while len(chosen) < lines and cand:
        def gain(s):
            c = count(s)
            return sum(min(c[k], max(need[k] - have[k], 0)) for k in need) / len(s) ** 0.5
        best = max(cand, key=gain)
        if gain(best) <= 0:
            break
        chosen.append(best); cand.remove(best); have.update(count(best))
    return chosen, have, need


def report(chosen, have, need):
    return {k: (have[k], need[k]) for k in need if have[k] < need[k]}


if __name__ == '__main__':
    ch, have, need = select()
    print(len(ch), 'sentences,', sum(len(s) for s in ch), 'characters; too long in pool:', [s for s in POOL if len(s) > 66][:3])
    print('below target (have, target):', report(ch, have, need))
