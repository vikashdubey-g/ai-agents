from chai_agent import calculate_bill, check_stock, get_order, ORDERS, place_order,search_knowledge

print(calculate_bill(items={"chai": 2, "samosa": 1}))   # expect 55
print(calculate_bill(items={"pizza": 1}))               # expect error
print(calculate_bill(items={"Chai": 1}))                # capital letter

print(calculate_bill(items={"chai": 2, "samosa": 1}))                  # expect 45
print(calculate_bill(items={"coffee": 3}))                             # expect 108
print(calculate_bill(items={"chai": 5}))                               # expect 90  (boundary)
print(calculate_bill(items={"chai": 1, "samosa": 1}))                  # expect 35  (no combo)
print(calculate_bill(items={"Chai": 2, "Samosa": 1}))                  # expect 45  (capitals)
print(calculate_bill(items={"chai": 4, "samosa": 2, "vada pav": 1}))   # you calculate it


print(check_stock(item="samosa"))    # expect {'item': 'samosa', 'left': 10}
print(check_stock(item="Vada Pav"))  # expect {'item': 'vada pav', 'left': 5}
print(check_stock(item="pizza"))

ORDERS.append({"order_id": 1, "customer": "Test", "items": {"chai": 2}, "total_inr": 40})

print(get_order(order_id=1))    # expect the full order
print(get_order(order_id=99))

print(place_order(items={"chai": 2, "samosa": 1}, customer_name="Vikash"))
# expect: "Not confirmed" error

print(place_order(items={"chai": 2, "samosa": 1}, customer_name="Vikash", confirmed=True))
# expect: order_id 1, total 45

print(check_stock(item="samosa"))   # expect left = ?
print(check_stock(item="chai"))     # expect left = ?

print(place_order(items={"chai": 2, "samosa": 50}, customer_name="Ravi", confirmed=True))
# expect: "Only ... samosa left"

print(check_stock(item="chai"))     # expect: SAME as before. Did the failed order touch it?
print(get_order(order_id=1))        # expect: Vikash's order


print(search_knowledge("Is samosa vegan?"))
print(search_knowledge("do you have wifi"))

print(search_knowledge("Do you have any plant-based snacks?"))
print(search_knowledge("Is there anything without dairy?"))
print(search_knowledge("When do you close on Sunday?"))
print(search_knowledge("Do you have WiFi?"))
print(search_knowledge("Can I pay with UPI?"))