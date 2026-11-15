"""Fixed display palette. Keys are versioned event properties, not categories."""
DEFAULT_COLOR='blue'
TITLE_INK='#202735'
PALETTE=(('yellow','노랑','#F4D76B'),('pink','분홍','#F0A5BC'),
         ('blue','파랑','#8DBBF3'),('green','초록','#9CD8B1'),
         ('purple','보라','#C1A8EF'),('orange','주황','#F5B889'),('gray','회색','#C3C7D0'))
COLORS={key:color for key,name,color in PALETTE}
NAMES={key:name for key,name,color in PALETTE}
