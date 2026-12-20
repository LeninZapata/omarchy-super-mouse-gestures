"""Movimiento → secuencia de direcciones U/D/L/R (ESQUEMA M2.T1).

Por qué así: un trazo cuenta cuando se recorren `segment_min` unidades en una dirección, y una
letra nueva solo aparece al cambiar de dirección. Así un gesto corto y uno largo dan la misma
secuencia (lo que pidió Lenin), y el temblor de la mano no añade letras: hasta que el
desplazamiento desde el último punto de giro no supera `segment_min` en el eje dominante, no
pasa nada.

Diagonales (C3b, Lenin 2026-12-20): con `diagonals`, un trazo a ±15° de 45° es una diagonal, con
los números del teclado numérico: 9=↗ 7=↖ 3=↘ 1=↙ (un carácter por trazo, sin chocar con «UR»).
En la esquina redondeada de una L (↓ luego →) siempre sale un tramo inclinado: por eso una
diagonal en medio del gesto queda «pendiente» y solo cuenta si el tramo siguiente sigue igual; si
viene una recta, se descarta. Al soltar, una diagonal pendiente solo cuenta si es TODO el gesto
(un ↗ corto suelto); detrás de otras letras sería el gancho del final del trazo.
"""

import math

# Coordenadas del ratón: X crece hacia la derecha, Y hacia abajo.
ARROWS = {"U": "↑", "D": "↓", "L": "←", "R": "→", "9": "↗", "7": "↖", "3": "↘", "1": "↙"}
DIAGONALS = {(1, -1): "9", (-1, -1): "7", (1, 1): "3", (-1, 1): "1"}
# El lado corto entre el largo por encima de tan(30°) = el ángulo está a menos de 15° de 45°.
DIAGONAL_RATIO = math.tan(math.radians(30))


class Recognizer:
    def __init__(self, segment_min: int, max_segments: int, diagonals: bool = False):
        self.segment_min = segment_min
        self.max_segments = max_segments
        self.diagonals = diagonals
        self.reset()

    def reset(self) -> None:
        self.x = self.y = 0          # posición acumulada desde la pulsación
        self.ax = self.ay = 0        # ancla: dónde empezó a medirse el trazo en curso
        self.letters = []
        self.pending = ""            # diagonal vista una vez: espera al tramo siguiente
        self.overflow = False        # más de max_segments: el gesto ya no vale

    @property
    def sequence(self) -> str:
        return "".join(self.letters) if self.letters else self.pending

    @property
    def valid(self) -> bool:
        seq = self.sequence
        return bool(seq) and not self.overflow and len(seq) <= self.max_segments

    def _direction(self, vx: int, vy: int) -> str:
        big, small = max(abs(vx), abs(vy)), min(abs(vx), abs(vy))
        if self.diagonals and small >= big * DIAGONAL_RATIO:
            return DIAGONALS[(1 if vx > 0 else -1, 1 if vy > 0 else -1)]
        if abs(vx) >= abs(vy):
            return "R" if vx > 0 else "L"
        return "D" if vy > 0 else "U"

    def _append(self, letter: str) -> None:
        if self.letters and self.letters[-1] == letter:
            return
        if len(self.letters) >= self.max_segments:
            self.overflow = True
            return
        self.letters.append(letter)

    def feed(self, dx: int, dy: int) -> bool:
        """Suma un movimiento. Devuelve True si la secuencia cambió (letra nueva, o una diagonal
        pendiente que aparece o se descarta)."""
        self.x += dx
        self.y += dy
        vx, vy = self.x - self.ax, self.y - self.ay
        if max(abs(vx), abs(vy)) < self.segment_min:
            return False
        letter = self._direction(vx, vy)
        # El ancla avanza siempre: el próximo giro se mide desde aquí, no desde el inicio.
        self.ax, self.ay = self.x, self.y
        before = self.sequence
        if letter in DIAGONALS.values():
            if self.letters and self.letters[-1] == letter:
                self.pending = ""                    # sigue la misma diagonal ya contada
            elif self.pending == letter:
                self.pending = ""                    # segundo tramo igual: ahora sí cuenta
                self._append(letter)
            else:
                self.pending = letter
        else:
            self.pending = ""                        # era la esquina de una L
            self._append(letter)
        return self.sequence != before
