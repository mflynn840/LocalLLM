import json
from prices import subtotal
from discount import apply_discount

def calculate(prices, rate):
    return apply_discount(subtotal(prices), rate)

if __name__ == '__main__':
    with open('results.json', 'w') as f:
        json.dump({'wrong': calculate([10, 20], 0.1)}, f)
