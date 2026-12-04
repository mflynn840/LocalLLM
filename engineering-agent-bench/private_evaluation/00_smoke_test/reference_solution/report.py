import json
from prices import subtotal
from discount import apply_discount

def calculate(prices, rate):
    return round(apply_discount(subtotal(prices), rate), 2)

if __name__ == '__main__':
    with open('results.json', 'w') as f:
        json.dump({'total': calculate([10, 20], 0.1)}, f)
