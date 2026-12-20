"""Movimiento → secuencia de direcciones U/D/L/R (ESQUEMA M2.T1).

Por qué así: un trazo cuenta cuando se recorren `segment_min` unidades en una dirección, y una
letra nueva solo aparece al cambiar de dirección. Así un gesto corto y uno largo dan la misma
secuencia (lo que pidió Lenin), y el temblor de la mano no añade letras: hasta que el
desplazamiento desde el último punto de giro no supera `segment_min` en el eje dominante, no
pasa nada.
"""

# Coordenadas del ratón: X crece hacia la derecha, Y hacia abajo.
ARROWS = {"U": "↑", "D": "↓", "L": "←", "R": "→"}


class Recognizer:
    def __init__(self, segment_min: int, max_segments: int):
        self.segment_min = segment_min
        self.max_segments = max_segments
        self.reset()

    def reset(self) -> None:
        self.x = self.y = 0          # posición acumulada desde la pulsación
        self.ax = self.ay = 0        # ancla: dónde empezó a medirse el trazo en curso
        self.letters = []
        self.overflow = False        # más de max_segments: el gesto ya no vale

    @property
    def sequence(self) -> str:
        return "".join(self.letters)

    @property
    def valid(self) -> bool:
        return bool(self.letters) and not self.overflow

    def feed(self, dx: int, dy: int) -> bool:
        """Suma un movimiento. Devuelve True si la secuencia cambió (hay una letra nueva)."""
        self.x += dx
        self.y += dy
        vx, vy = self.x - self.ax, self.y - self.ay
        if max(abs(vx), abs(vy)) < self.segment_min:
            return False
        if abs(vx) >= abs(vy):
            letter = "R" if vx > 0 else "L"
        else:
            letter = "D" if vy > 0 else "U"
        # El ancla avanza siempre: el próximo giro se mide desde aquí, no desde el inicio.
        self.ax, self.ay = self.x, self.y
        if self.letters and self.letters[-1] == letter:
            return False
        if len(self.letters) >= self.max_segments:
            self.overflow = True
            return False
        self.letters.append(letter)
        return True
