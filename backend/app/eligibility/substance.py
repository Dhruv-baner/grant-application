"""How much of a description is about the project itself, as opposed to R&D vocabulary and filler.

Real descriptions are full of the project's own words (a sensor, a gripper, a truck). A description built from the words an R&D
claim is expected to contain, with nothing about the work itself, is a warning sign. This is a hint for the rules, not a judgement."""
import re
from functools import lru_cache

from .config import SignalConfig

STOP = set("""about above after again against also another because been before being below between both cannot could does doing done down each
either else even ever from further have having here hers herself himself into itself just like made make many might more most much must
myself only other ours ourselves over same should since some such than that their theirs them themselves then there these they this those
through under until very were what when where which while whom will with within without would your yours yourself yourselves
aber alle allem allen aller alles also anderen auch dass dein denn dies diese diesem diesen dieser dieses doch dort durch eine einem einen
einer eines einige euch eure haben hatte hier ihre ihrem ihren ihrer immer jede jeder jedes kann kein keine keinen keinem können machen
manche mehr nach nicht nichts noch oder ohne sehr sein seine seinem seinen seiner sich sind soll sollen sowie über unter viel vom von
vor wann warum weil welche wenn werden wieder wird wollen worden wurde wurden zum zur zwischen""".split())
# Words that fill claims about uncertainty and novelty without saying anything about the project.
FILLER = set("""outcome outcomes result results thing things way ways kind sort something anything nothing everything possible possibly
whether question questions answer answers case cases point points part parts time times first second third high higher low lower
good better best well often always never still already really quite rather ergebnis ergebnisse sache sachen möglich frage fragen""".split())
_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)


@lru_cache(maxsize=8)
def _stems(phrases: tuple[str, ...]) -> frozenset[str]:
    return frozenset(w[:7] for phrase in phrases for w in re.findall(r"[^\W\d_]{4,}", phrase.lstrip("*").lower(), re.UNICODE))


def vocabulary(config: SignalConfig) -> frozenset[str]:
    """The word beginnings that appear in the signal phrases, so 'uncertainty' counts as R&D vocabulary through 'uncertain'."""
    return _stems(tuple(p for s in config.signals for p in s.phrases))


def specificity(text: str, config: SignalConfig) -> tuple[float, int]:
    """(share of words that are about the project itself, number of words counted). Words of 4 or more letters only."""
    stems = vocabulary(config)
    words = [w.lower() for w in _WORD.findall(text)]
    counted = [w for w in words if w not in STOP]
    if not counted:
        return 0.0, 0
    own = [w for w in counted if w not in FILLER and not any(w[:k] in stems for k in range(4, 8))]
    return len(own) / len(counted), len(counted)
