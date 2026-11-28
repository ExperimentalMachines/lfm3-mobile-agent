"""Forkful (simulated food-delivery app, round 15 held-out app category): every piece of seeded data, built
deterministically from one integer seed. Pure Python (no Flask), so the task templates (eval/pool/tasks_sim_food.py)
can read the same catalogue to pick targets; they re-implement pricing themselves so the server's arithmetic is
checked, not copied.

build(seed) returns (read-only, cached):
  groups / options     option-group templates shared by menu items ("one" = pick exactly one, "many" = up to max)
  restaurants / items  30 restaurants (10 cuisines x 3) with seeded ratings, fees, ETAs and per-restaurant prices
  addresses, offers, history (past orders), settings (onboarding / permissions), terms (seeded facts) + terms_text
"""
import datetime
import functools
import random

# ------------------------------------------------------------------ option-group templates
# key, name, kind, max (many), default option index (one; None = the customer must choose), [(option, price delta)]
GROUPS = [
    ("size_rl", "Size", "one", 1, None, [("Regular", 0), ("Large", 350)]),
    ("size_sml", "Size", "one", 1, None, [("Small", 0), ("Medium", 250), ("Large", 450)]),
    ("size_pizza", "Size", "one", 1, None, [("10-inch", 0), ("12-inch", 300), ("14-inch", 600)]),
    ("size_drink", "Size", "one", 1, 0, [("Regular", 0), ("Large", 120)]),
    ("spice", "Spice level", "one", 1, 0, [("Mild", 0), ("Medium", 0), ("Hot", 0), ("Extra hot", 0)]),
    ("thai_add", "Add-ons", "many", 3, None, [("Extra tofu", 150), ("Extra fried tofu", 200), ("Tofu puffs", 150),
                                              ("Extra shrimp", 350), ("Fried egg", 120), ("Extra peanuts", 80)]),
    ("thai_out", "Leave out", "many", 4, None, [("No peanuts", 0), ("No bean sprouts", 0), ("No egg", 0),
                                                ("No fish sauce", 0)]),
    ("curry_add", "Add-ons", "many", 2, None, [("Extra chicken", 300), ("Extra tofu", 150), ("Jasmine rice", 200),
                                               ("Sticky rice", 250), ("Roti", 200)]),
    ("ramen_add", "Toppings", "many", 3, None, [("Seasoned egg", 150), ("Soft-boiled egg", 120), ("Extra chashu", 350),
                                                ("Corn", 80), ("Nori", 60), ("Bamboo shoots", 100)]),
    ("ramen_out", "Leave out", "many", 3, None, [("No scallions", 0), ("No garlic oil", 0), ("No sesame", 0)]),
    ("pho_add", "Add-ons", "many", 3, None, [("Extra brisket", 300), ("Extra rare beef", 300), ("Beef balls", 250),
                                             ("Extra noodles", 200), ("Fried shallots", 60)]),
    ("pho_out", "Leave out", "many", 3, None, [("No onions", 0), ("No cilantro", 0), ("No bean sprouts", 0),
                                               ("No basil", 0)]),
    ("korean_add", "Add-ons", "many", 2, None, [("Fried egg", 120), ("Raw egg yolk", 100), ("Extra bulgogi", 350),
                                                ("Extra kimchi", 100), ("Kimchi on the side", 100)]),
    ("korean_out", "Leave out", "many", 3, None, [("No gochujang", 0), ("No sesame", 0), ("No mushrooms", 0)]),
    ("mex_add", "Add-ons", "many", 3, None, [("Guacamole", 200), ("Guacamole on the side", 200), ("Sour cream", 80),
                                             ("Extra cheese", 100), ("Jalapenos", 60)]),
    ("mex_out", "Leave out", "many", 3, None, [("No beans", 0), ("No rice", 0), ("No onions", 0), ("No cilantro", 0)]),
    ("indian_add", "Add-ons", "many", 2, None, [("Garlic naan", 250), ("Butter naan", 220), ("Extra paneer", 250),
                                                ("Raita", 150), ("Pilau rice", 200)]),
    ("indian_out", "Leave out", "many", 2, None, [("No cream", 0), ("No coriander", 0), ("No onions", 0)]),
    ("pizza_add", "Extra toppings", "many", 4, None, [("Mushrooms", 150), ("Extra mozzarella", 200),
                                                      ("Buffalo mozzarella", 300), ("Olives", 120),
                                                      ("Chili flakes", 0), ("Fresh basil", 50)]),
    ("burger_add", "Add-ons", "many", 3, None, [("Bacon", 200), ("Extra patty", 350), ("Cheddar", 100),
                                                ("Smoked cheddar", 120), ("Fried onions", 80)]),
    ("burger_out", "Leave out", "many", 4, None, [("No pickles", 0), ("No onions", 0), ("No sauce", 0),
                                                  ("No lettuce", 0)]),
    ("med_add", "Add-ons", "many", 3, None, [("Halloumi", 250), ("Extra falafel", 200), ("Hummus", 120),
                                             ("Pickled turnips", 60), ("Feta", 150)]),
    ("med_out", "Leave out", "many", 3, None, [("No tahini", 0), ("No onions", 0), ("No chili sauce", 0)]),
    ("dumplings", "Portion", "one", 1, None, [("6 pieces", 0), ("10 pieces", 400)]),
    ("bao_fill", "Bao filling", "one", 1, None, [("Pork belly", 0), ("Crispy chicken", 0), ("Mushroom", 0),
                                                 ("Fried tofu", 0)]),
    ("drink_bao", "Drink", "one", 1, None, [("Jasmine iced tea", 0), ("Lemonade", 0), ("Lychee soda", 50),
                                            ("Oolong tea", 0)]),
    ("meal_burger", "Burger", "one", 1, None, [("Classic smash", 0), ("Double cheese", 200), ("Crispy chicken", 100)]),
    ("meal_side", "Side", "one", 1, None, [("Fries", 0), ("Sweet potato fries", 100), ("Side salad", 0)]),
    ("drink_meal", "Drink", "one", 1, None, [("Cola", 0), ("Lemonade", 0), ("Iced tea", 0), ("Sparkling water", 0)]),
    ("taco_fill", "Tacos", "one", 1, None, [("Al pastor", 0), ("Chicken tinga", 0), ("Mushroom", 0)]),
    ("drink_mex", "Drink", "one", 1, None, [("Horchata", 0), ("Lemonade", 0), ("Hibiscus agua fresca", 0),
                                            ("Lime soda", 0)]),
    ("gyoza_fill", "Gyoza", "one", 1, None, [("Pork", 0), ("Chicken", 0), ("Vegetable", 0)]),
    ("drink_ramen", "Drink", "one", 1, None, [("Green tea", 0), ("Lemonade", 0), ("Yuzu soda", 50),
                                              ("Melon soda", 50)]),
    ("wings_count", "Portion", "one", 1, None, [("Half (6 pcs)", 0), ("Whole (12 pcs)", 700)]),
    ("wings_sauce", "Sauce", "one", 1, None, [("Soy garlic", 0), ("Sweet & spicy", 0), ("Honey butter", 0)]),
]

# ------------------------------------------------------------------ menus
# per cuisine: 3 restaurants (name, tagline) and items (category, name, base cents, description, groups, carried by)
# "carried by" lists the restaurant indices (0/1/2) that sell the item: shared dishes are the distractors.
MENUS = {
    "Thai": {
        "rests": [("Lotus Lane Thai", "Wok-fired noodles and slow curries"), ("Siam Sidewalk", "Street-cart classics"),
                  ("Basil & Lime Kitchen", "Bright, herby, home-style")],
        "items": [
            ("Starters", "Spring Rolls", 650, "Crispy vegetable rolls, sweet chili dip", [], "012"),
            ("Starters", "Chicken Satay", 850, "Four skewers, peanut sauce", [], "01"),
            ("Starters", "Fish Cakes", 800, "With cucumber relish", [], "2"),
            ("Noodles", "Pad Thai", 1250, "Rice noodles, tamarind, egg, peanuts",
             ["size_rl", "spice", "thai_add", "thai_out"], "012"),
            ("Noodles", "Pad See Ew", 1250, "Wide noodles, soy, Chinese broccoli", ["size_rl", "thai_add"], "01"),
            ("Noodles", "Drunken Noodles", 1300, "Holy basil, chili, wide noodles", ["size_rl", "spice", "thai_add"], "12"),
            ("Curries", "Green Curry", 1350, "Coconut, Thai eggplant, basil", ["size_rl", "spice", "curry_add"], "012"),
            ("Curries", "Massaman Curry", 1400, "Potato, peanut, warm spices", ["size_rl", "curry_add"], "02"),
            ("Curries", "Red Curry", 1350, "Bamboo shoots, red chili paste", ["size_rl", "spice", "curry_add"], "1"),
            ("Drinks", "Thai Iced Tea", 450, "Sweet, creamy, strong", ["size_drink"], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "012"),
            ("Drinks", "Coconut Water", 400, "Chilled", [], "02"),
        ]},
    "Chinese": {
        "rests": [("Bao Corner", "Fluffy bao, steamed every morning"), ("Bao & Broth", "Bao, noodles and big bowls"),
                  ("Red Lantern Dumplings", "Hand-folded dumplings")],
        "items": [
            ("Bao", "Pork Belly Bao", 700, "Two buns, braised pork belly, pickles", [], "012"),
            ("Bao", "Crispy Chicken Bao", 650, "Two buns, chili mayo", [], "01"),
            ("Bao", "Mushroom Bao", 600, "Two buns, shiitake, hoisin", [], "01"),
            ("Sets", "Bao Lunch Set", 1450, "Two bao of your choice, slaw and a drink", ["bao_fill", "drink_bao"], "01"),
            ("Dumplings", "Pork & Chive Dumplings", 850, "Pan-fried or steamed", ["dumplings"], "012"),
            ("Dumplings", "Prawn Har Gow", 900, "Steamed crystal dumplings", ["dumplings"], "12"),
            ("Dumplings", "Wontons in Chili Oil", 900, "Sichuan pepper, black vinegar", ["spice"], "02"),
            ("Noodles & Rice", "Dan Dan Noodles", 1200, "Minced pork, sesame, chili", ["size_rl", "spice"], "12"),
            ("Noodles & Rice", "Egg Fried Rice", 700, "Wok-tossed, scallion", ["size_rl"], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "01"),
            ("Drinks", "Jasmine Iced Tea", 350, "Lightly sweet", ["size_drink"], "012"),
            ("Drinks", "Lychee Soda", 400, "Sparkling", [], "01"),
        ]},
    "Japanese": {
        "rests": [("Tsuki Ramen Bar", "Twelve-hour broths"), ("Hanabi Sushi", "Rolls, nigiri and bento"),
                  ("Kumo Noodle House", "Ramen and gyoza")],
        "items": [
            ("Ramen", "Tonkotsu Ramen", 1450, "Pork bone broth, chashu, egg", ["size_rl", "ramen_add", "ramen_out"], "02"),
            ("Ramen", "Shoyu Ramen", 1350, "Soy broth, chicken, nori", ["size_rl", "ramen_add", "ramen_out"], "02"),
            ("Ramen", "Spicy Miso Ramen", 1500, "Miso, chili, minced pork",
             ["size_rl", "spice", "ramen_add", "ramen_out"], "02"),
            ("Sets", "Gyoza Lunch Set", 1350, "Six gyoza, rice, salad and a drink", ["gyoza_fill", "drink_ramen"], "02"),
            ("Sushi", "Salmon Nigiri", 900, "Four pieces", [], "1"),
            ("Sushi", "Spicy Tuna Roll", 1000, "Eight pieces", [], "1"),
            ("Sushi", "California Roll", 950, "Crab, avocado, cucumber", [], "12"),
            ("Sushi", "Sushi Platter", 2400, "Chef's selection, 18 pieces", [], "1"),
            ("Sides", "Gyoza", 700, "Pan-fried dumplings", ["gyoza_fill"], "012"),
            ("Sides", "Edamame", 500, "Sea salt", [], "012"),
            ("Sides", "Karaage", 800, "Fried chicken, yuzu mayo", [], "02"),
            ("Drinks", "Green Tea", 300, "Hot or iced", [], "012"),
            ("Drinks", "Yuzu Soda", 450, "Sparkling citrus", [], "02"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "1"),
        ]},
    "Indian": {
        "rests": [("Saffron Hearth", "Charcoal tandoor and rich curries"), ("Tandoor Tales", "North Indian favourites"),
                  ("Masala Junction", "Curries, biryani, chaat")],
        "items": [
            ("Curries", "Butter Chicken", 1450, "Tomato, butter, fenugreek",
             ["size_rl", "spice", "indian_add", "indian_out"], "012"),
            ("Curries", "Paneer Tikka Masala", 1350, "Charred paneer, creamy sauce",
             ["size_rl", "spice", "indian_add", "indian_out"], "012"),
            ("Curries", "Chana Masala", 1150, "Chickpeas, ginger, tomato", ["size_rl", "spice", "indian_add"], "12"),
            ("Curries", "Lamb Rogan Josh", 1650, "Kashmiri chili, slow-cooked", ["size_rl", "spice", "indian_add"], "01"),
            ("Biryani", "Chicken Biryani", 1500, "Basmati, saffron, raita", ["size_rl", "spice"], "02"),
            ("Biryani", "Vegetable Biryani", 1300, "Basmati, saffron, raita", ["size_rl", "spice"], "02"),
            ("Breads", "Garlic Naan", 350, "Brushed with garlic butter", [], "012"),
            ("Breads", "Butter Naan", 320, "Soft and buttery", [], "012"),
            ("Breads", "Peshwari Naan", 380, "Coconut, almond, raisin", [], "1"),
            ("Drinks", "Mango Lassi", 450, "Yogurt and mango", ["size_drink"], "012"),
            ("Drinks", "Salted Lassi", 420, "Cumin, mint", [], "12"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", [], "0"),
        ]},
    "Mexican": {
        "rests": [("Casa Cilantro", "Burritos built your way"), ("El Nopal Taqueria", "Tacos al pastor off the spit"),
                  ("Salsa Verde Shack", "Bowls, burritos, big salsa bar")],
        "items": [
            ("Burritos", "Chicken Burrito", 1150, "Grilled chicken, rice, beans, salsa",
             ["size_rl", "mex_add", "mex_out"], "012"),
            ("Burritos", "Carnitas Burrito", 1250, "Slow-cooked pork, rice, beans", ["size_rl", "mex_add", "mex_out"], "012"),
            ("Burritos", "Veggie Burrito", 1050, "Peppers, black beans, corn", ["size_rl", "mex_add", "mex_out"], "12"),
            ("Burritos", "Chicken Burrito Bowl", 1050, "All the burrito, no tortilla", ["mex_add", "mex_out"], "02"),
            ("Tacos", "Al Pastor Tacos", 1000, "Three tacos, pineapple, onion", ["mex_add"], "012"),
            ("Tacos", "Fish Tacos", 1100, "Three tacos, chipotle slaw", [], "01"),
            ("Tacos", "Taco Plate", 1400, "Three tacos, rice, beans and a drink", ["taco_fill", "drink_mex"], "01"),
            ("Sides", "Chips & Guacamole", 600, "Made to order", [], "012"),
            ("Sides", "Elote", 450, "Grilled corn, cotija, lime", [], "12"),
            ("Drinks", "Horchata", 400, "Rice, cinnamon", ["size_drink"], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "012"),
            ("Drinks", "Hibiscus Agua Fresca", 400, "Tart and floral", [], "02"),
        ]},
    "Italian": {
        "rests": [("Forno Verde", "Wood-fired pizza"), ("Little Napoli Slice", "Big pies, thin crust"),
                  ("Trattoria Fumo", "Fresh pasta daily")],
        "items": [
            ("Pizza", "Margherita", 1100, "Tomato, mozzarella, basil", ["size_pizza", "pizza_add"], "012"),
            ("Pizza", "Diavola", 1300, "Spicy salami, chili oil", ["size_pizza", "pizza_add"], "012"),
            ("Pizza", "Quattro Formaggi", 1400, "Four cheeses", ["size_pizza", "pizza_add"], "12"),
            ("Pizza", "Funghi", 1250, "Mushrooms, thyme, garlic", ["size_pizza", "pizza_add"], "02"),
            ("Pasta", "Spaghetti Carbonara", 1350, "Guanciale, egg yolk, pecorino", ["size_rl"], "02"),
            ("Pasta", "Penne Arrabbiata", 1150, "Tomato, garlic, chili", ["size_rl", "spice"], "012"),
            ("Pasta", "Lasagne", 1450, "Beef ragu, bechamel", [], "12"),
            ("Sides", "Garlic Bread", 500, "With rosemary", [], "012"),
            ("Sides", "Burrata Salad", 950, "Tomatoes, basil oil", [], "01"),
            ("Drinks", "Sparkling Lemonade", 380, "Lightly sweet", [], "012"),
            ("Drinks", "Still Water", 200, "500 ml", [], "012"),
            ("Drinks", "Blood Orange Soda", 380, "Sparkling", [], "12"),
        ]},
    "Burgers": {
        "rests": [("Smash & Stack", "Crispy-edge smash burgers"), ("Griddle Gang", "Burgers, shakes, late nights"),
                  ("The Patty Wagon", "Grass-fed beef, brioche buns")],
        "items": [
            ("Burgers", "Classic Smash Burger", 1150, "Two thin patties, cheese, pickles",
             ["burger_add", "burger_out"], "012"),
            ("Burgers", "Double Cheeseburger", 1350, "Two patties, double cheese", ["burger_add", "burger_out"], "012"),
            ("Burgers", "Crispy Chicken Burger", 1200, "Buttermilk chicken, slaw", ["burger_add", "burger_out"], "12"),
            ("Burgers", "Veggie Burger", 1100, "Black bean patty, avocado", ["burger_add", "burger_out"], "02"),
            ("Meals", "Burger Meal", 1650, "A burger, a side and a drink", ["meal_burger", "meal_side", "drink_meal"], "01"),
            ("Sides", "Fries", 400, "Skin-on", ["size_rl"], "012"),
            ("Sides", "Sweet Potato Fries", 500, "With chipotle mayo", ["size_rl"], "012"),
            ("Sides", "Onion Rings", 450, "Beer-battered", [], "12"),
            ("Drinks", "Cola", 300, "Can", ["size_drink"], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "012"),
            ("Drinks", "Vanilla Shake", 550, "Thick", [], "01"),
            ("Drinks", "Iced Tea", 320, "Peach", [], "2"),
        ]},
    "Korean": {
        "rests": [("Seoul Spoon", "Stone bowls and banchan"), ("Gochu Grill", "Fried chicken and grill plates"),
                  ("Hanok Bowl", "Rice bowls, made light")],
        "items": [
            ("Bowls", "Bibimbap", 1350, "Rice, vegetables, gochujang, egg", ["size_rl", "korean_add", "korean_out"], "012"),
            ("Bowls", "Dolsot Bibimbap", 1500, "Served sizzling in a stone bowl", ["korean_add", "korean_out"], "01"),
            ("Bowls", "Bulgogi Rice Bowl", 1400, "Marinated beef, rice, pickles", ["size_rl", "korean_add"], "12"),
            ("Mains", "Korean Fried Chicken", 1400, "Double-fried, glazed", ["wings_count", "wings_sauce"], "012"),
            ("Mains", "Japchae", 1200, "Glass noodles, vegetables", ["size_rl"], "02"),
            ("Mains", "Kimchi Fried Rice", 1150, "Topped with a fried egg", ["size_rl", "korean_add"], "012"),
            ("Sides", "Kimchi", 350, "House-fermented", [], "012"),
            ("Sides", "Tteokbokki", 900, "Rice cakes, chili sauce", ["spice"], "12"),
            ("Drinks", "Barley Tea", 300, "Roasted, unsweetened", [], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", ["size_drink"], "02"),
            ("Drinks", "Plum Soda", 400, "Sparkling", [], "1"),
        ]},
    "Vietnamese": {
        "rests": [("Saigon Steam", "Pho simmered overnight"), ("Lemongrass Lane", "Fresh rolls, noodles, banh mi"),
                  ("Little Hanoi Pho", "Northern-style pho")],
        "items": [
            ("Pho", "Beef Pho", 1350, "Brisket, rare beef, rice noodles", ["size_sml", "pho_add", "pho_out"], "012"),
            ("Pho", "Chicken Pho", 1250, "Poached chicken, clear broth", ["size_sml", "pho_add", "pho_out"], "012"),
            ("Pho", "Tofu Pho", 1200, "Fried tofu, mushroom broth", ["size_sml", "pho_add", "pho_out"], "12"),
            ("Banh Mi", "Grilled Pork Banh Mi", 900, "Pickled carrot, pate, herbs", [], "012"),
            ("Banh Mi", "Lemongrass Tofu Banh Mi", 850, "Pickles, chili, herbs", [], "01"),
            ("Noodles", "Bun Cha", 1300, "Grilled pork, vermicelli, herbs", ["size_rl"], "02"),
            ("Noodles", "Pad Thai Bowl", 1150, "Our take on the Thai classic", ["size_rl"], "1"),
            ("Rolls", "Fresh Spring Rolls", 700, "Rice paper, shrimp, herbs", [], "012"),
            ("Drinks", "Vietnamese Iced Coffee", 450, "Condensed milk", [], "012"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", [], "012"),
            ("Drinks", "Sugarcane Juice", 420, "Pressed to order", [], "2"),
        ]},
    "Mediterranean": {
        "rests": [("Olive & Ember", "Charcoal grill and mezze"), ("Falafel Yard", "Falafel fried to order"),
                  ("Levant Table", "Wraps, plates and dips")],
        "items": [
            ("Wraps", "Falafel Wrap", 950, "Tahini, pickles, salad", ["med_add", "med_out"], "012"),
            ("Wraps", "Chicken Shawarma Wrap", 1100, "Garlic sauce, pickles", ["med_add", "med_out"], "012"),
            ("Wraps", "Halloumi Wrap", 1050, "Grilled halloumi, mint", ["med_add", "med_out"], "12"),
            ("Plates", "Mezze Platter", 1600, "Hummus, baba ganoush, falafel, pita", ["size_rl"], "02"),
            ("Plates", "Lamb Kofta Plate", 1650, "Rice, salad, yogurt", ["size_rl", "med_add"], "01"),
            ("Plates", "Falafel Bowl", 1150, "Rice, salad, tahini", ["med_add", "med_out"], "012"),
            ("Sides", "Hummus & Pita", 600, "Warm pita", [], "012"),
            ("Sides", "Tabbouleh", 550, "Parsley, bulgur, lemon", [], "12"),
            ("Drinks", "Mint Lemonade", 400, "Blended with ice", [], "012"),
            ("Drinks", "Ayran", 300, "Salted yogurt drink", [], "12"),
            ("Drinks", "Lemonade", 350, "Fresh-squeezed", [], "0"),
        ]},
}
CUISINES = list(MENUS)
SHORT = {"Thai": "THAI", "Chinese": "DIMSUM", "Japanese": "UMAMI", "Indian": "CURRY", "Mexican": "TACO",
         "Italian": "PASTA", "Burgers": "BURGER", "Korean": "KOREA", "Vietnamese": "PHO", "Mediterranean": "MEZZE"}
RATINGS = [3.7, 3.8, 3.9, 4.0, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9]
FEES = [99, 149, 199, 249, 299, 349, 399]
# restaurants whose sets carry a drink choice (reorder tasks) and their look-alike sibling with the same set
SET_ITEMS = {"Bao Corner": "Bao Lunch Set", "Smash & Stack": "Burger Meal", "Casa Cilantro": "Taco Plate",
             "Tsuki Ramen Bar": "Gyoza Lunch Set"}
SIBLINGS = {"Bao Corner": "Bao & Broth", "Smash & Stack": "Griddle Gang", "Casa Cilantro": "El Nopal Taqueria",
            "Tsuki Ramen Bar": "Kumo Noodle House"}
HOME_STREETS = ["14 Alder Row", "3 Juniper Court", "88 Wren Street", "51 Marlow Avenue", "7 Thistle Close",
                "230 Harbour Road"]
WORK_STREETS = ["40 Mercer Plaza", "Unit 5, Foundry Yard", "12 Kiln Street", "9 Exchange Square", "77 Dockside Way"]
THIRD = [("Gym", ["2 Granite Lane", "15 Ridge Road"]), ("Parents", ["61 Orchard Hill", "4 Bramble Way"]),
         ("Partner", ["19 Lantern Mews", "102 Cedar Park"])]
DETAILS = ["Flat 3", "Ring twice", "Leave at reception", "Blue door", "Floor 4", ""]
OLD_COMMENTS = ["Great as always", "Arrived a bit late", "Perfect, thanks", "Fries were soggy", "Generous portions", ""]
TODAY = datetime.date(2026, 11, 29)   # the app's fixed calendar (no wall clock anywhere)
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LOCATION_CHOICES = ["precise", "approximate", "off"]
NOTIFY_CHOICES = ["all", "order_updates", "off"]
DEFAULT_TIP = {"kind": "pct", "value": 10}


def day_label(offset):
    d = TODAY - datetime.timedelta(days=offset)
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"


def unit_price(c, item_id, options):
    return c["items"][item_id]["price"] + sum(c["options"][o]["delta"] for o in options)


def random_config(rng, c, item_id, keep_default=0.6):
    """A valid option set for an item: one option for every pick-one group, 0-2 for every pick-many group."""
    out = []
    for gid in c["items"][item_id]["groups"]:
        g = c["groups"][gid]
        if g["kind"] == "one":
            out.append(g["default"] if g["default"] and rng.random() < keep_default else rng.choice(g["options"]))
        else:
            out += rng.sample(g["options"], rng.randint(0, min(2, g["max"])))
    return sorted(out)


def item_by_name(c, rid, name):
    return next((i for i in c["restaurants"][rid]["items"] if c["items"][i]["name"] == name), None)


def rest_by_name(c, name):
    return next(r["id"] for r in c["restaurants"].values() if r["name"] == name)


@functools.lru_cache(maxsize=64)
def build(seed):
    rng = random.Random(int(seed))
    groups, options, gkey = {}, {}, {}
    oid = 0
    for gi, (key, name, kind, mx, default, opts) in enumerate(GROUPS, 1):
        g = {"id": gi, "key": key, "name": name, "kind": kind, "max": mx, "default": None, "options": []}
        for j, (oname, delta) in enumerate(opts):
            oid += 1
            options[oid] = {"id": oid, "name": oname, "delta": delta, "group": gi}
            g["options"].append(oid)
            if default == j:
                g["default"] = oid
        groups[gi], gkey[key] = g, gi

    restaurants, items = {}, {}
    rid = iid = 0
    for cu in CUISINES:
        ratings = rng.sample(RATINGS, 3)
        for k, (rname, tagline) in enumerate(MENUS[cu]["rests"]):
            rid += 1
            lo = rng.choice([15, 20, 25, 30, 35])
            r = {"id": rid, "name": rname, "cuisine": cu, "tagline": tagline, "rating": ratings[k],
                 "reviews": rng.randint(60, 2400), "eta": [lo, lo + 10], "fee": rng.choice(FEES),
                 "hue": (rid * 47) % 360, "categories": [], "items": []}
            for catg, iname, base, desc, gks, at in MENUS[cu]["items"]:
                if str(k) not in at:
                    continue
                iid += 1
                off = rng.choice([-50, 0, 0, 50]) if base < 500 else rng.choice([-100, -50, 0, 50, 100, 150])
                items[iid] = {"id": iid, "rid": rid, "name": iname, "category": catg, "desc": desc,
                              "price": base + off, "groups": [gkey[x] for x in gks]}
                r["items"].append(iid)
                if catg not in r["categories"]:
                    r["categories"].append(catg)
            restaurants[rid] = r
    order = list(restaurants)
    rng.shuffle(order)
    for pos, x in enumerate(order):
        restaurants[x]["rank"] = pos
    c = {"seed": int(seed), "groups": groups, "options": options, "restaurants": restaurants, "items": items}

    # ---- saved addresses (ids 1..3) and the default one
    third_label, third_streets = rng.choice(THIRD)
    addrs = [{"id": 1, "label": "Home", "street": rng.choice(HOME_STREETS), "details": rng.choice(DETAILS)},
             {"id": 2, "label": "Work", "street": rng.choice(WORK_STREETS), "details": rng.choice(DETAILS)},
             {"id": 3, "label": third_label, "street": rng.choice(third_streets), "details": ""}]
    default_id = 1 if rng.random() < 0.65 else 2
    for a in addrs:
        a["default"] = a["id"] == default_id
    c["addresses"] = addrs

    # ---- offers (account > Offers & promo codes): one active code per promo cuisine plus near-misses
    pa, pb, pc = rng.sample(CUISINES, 3)
    v = rng.choice([3, 4, 5])
    offers = [
        {"code": f"{SHORT[pa]}{v}", "title": f"${v} off {pa}", "kind": "flat", "value": v * 100, "min": 2000,
         "cap": 0, "cuisine": pa, "status": "active", "note": f"{pa} restaurants · orders over $20"},
        {"code": f"{SHORT[pa]}FEST", "title": f"25% off {pa}", "kind": "pct", "value": 25, "min": 0, "cap": 1000,
         "cuisine": pa, "status": "expired", "note": f"{pa} restaurants · ended 15 Nov"},
        {"code": f"{SHORT[pa]}FEAST", "title": f"$8 off big {pa} orders", "kind": "flat", "value": 800, "min": 4500,
         "cap": 0, "cuisine": pa, "status": "active", "note": f"{pa} restaurants · orders over $45"},
        {"code": f"{SHORT[pb]}15", "title": f"15% off {pb}", "kind": "pct", "value": 15, "min": 2500, "cap": 600,
         "cuisine": pb, "status": "active", "note": f"{pb} restaurants · orders over $25 · up to $6 off"},
        {"code": f"{SHORT[pb]}10", "title": f"10% off {pb}", "kind": "pct", "value": 10, "min": 0, "cap": 500,
         "cuisine": pb, "status": "used", "note": f"{pb} restaurants · one use per account"},
        {"code": f"FREE{SHORT[pc]}", "title": f"Free delivery on {pc}", "kind": "freedel", "value": 0, "min": 1500,
         "cap": 0, "cuisine": pc, "status": "active", "note": f"{pc} restaurants · orders over $15"},
        {"code": "WELCOME10", "title": "$10 off your first order", "kind": "flat", "value": 1000, "min": 0, "cap": 0,
         "cuisine": None, "status": "used", "note": "Any restaurant · first order only"},
        {"code": "BIGNIGHT", "title": "20% off a big night in", "kind": "pct", "value": 20, "min": 6000, "cap": 1200,
         "cuisine": None, "status": "active", "note": "Any restaurant · orders over $60 · up to $12 off"},
    ]
    rng.shuffle(offers)
    for i, o in enumerate(offers, 1):
        o["id"] = i
    c["offers"] = offers

    # ---- order history: two "regular" restaurants with an older and a newer order (the newer has the set),
    # their look-alike siblings with one order each, four other restaurants; the newest order is still on the way
    by_name = {r["name"]: r["id"] for r in restaurants.values()}
    regs = rng.sample(sorted(SET_ITEMS), 2)
    used = set(regs) | {SIBLINGS[x] for x in regs}
    others = rng.sample(sorted(n for n in by_name if n not in used), 4)

    def lines_for(rid_, n, must=None, qty_max=2):
        pool = [i for i in restaurants[rid_]["items"] if i != must]
        picks = ([must] if must else []) + rng.sample(pool, n)
        return [{"item_id": i, "qty": 1 if i == must else rng.randint(1, qty_max), "options": random_config(rng, c, i),
                 "note": ""} for i in picks]

    specs = []
    for name in regs:
        r_ = by_name[name]
        set_id = item_by_name(c, r_, SET_ITEMS[name])
        non_set = [i for i in restaurants[r_]["items"] if i != set_id]
        old = [{"item_id": i, "qty": rng.randint(1, 2), "options": random_config(rng, c, i), "note": ""}
               for i in rng.sample(non_set, 2)]
        specs.append({"rid": r_, "role": "reg_old", "lines": old})
        specs.append({"rid": r_, "role": "reg_new", "lines": lines_for(r_, rng.randint(1, 2), must=set_id)})
        sib = by_name[SIBLINGS[name]]
        specs.append({"rid": sib, "role": "sib", "lines": lines_for(sib, 1, must=item_by_name(c, sib, SET_ITEMS[name]))})
    for name in others:
        specs.append({"rid": by_name[name], "role": "other", "lines": lines_for(by_name[name], rng.randint(1, 3))})
    active = specs.pop()                        # the last "other": the order currently on the way
    rng.shuffle(specs)
    for name in regs:                           # an older order always comes before the newer one
        ii = [k for k, s in enumerate(specs) if s["rid"] == by_name[name] and s["role"] in ("reg_old", "reg_new")]
        if specs[ii[0]]["role"] == "reg_new":
            specs[ii[0]], specs[ii[1]] = specs[ii[1]], specs[ii[0]]
    specs.append(active)
    offsets = sorted(rng.sample(range(1, 40), len(specs) - 1), reverse=True) + [0]
    cancel_k = rng.choice([k for k, s in enumerate(specs[:-1]) if s["role"] == "other"])
    history = []
    for k, (s, off) in enumerate(zip(specs, offsets), 1):
        status = "on_the_way" if k == len(specs) else ("cancelled" if k - 1 == cancel_k else "delivered")
        rated = status == "delivered" and rng.random() < 0.4
        if s["role"] == "reg_new":              # reorder tasks: the newest order from a regular used the defaults
            addr, tip = default_id, dict(DEFAULT_TIP)
        else:
            addr = rng.choice([1, 2, 3])
            tip = rng.choice([{"kind": "pct", "value": x} for x in (0, 10, 15, 20)] +
                             [{"kind": "custom", "cents": rng.choice([200, 300, 500])}])
        history.append({"id": k, "rid": s["rid"], "role": s["role"], "status": status,
                        "placed": "Today" if off == 0 else day_label(off), "when": "now", "address_id": addr,
                        "lines": s["lines"], "tip": tip, "promo": "WELCOME10" if k == 1 else None,
                        "rating": rng.randint(3, 5) if rated else None,
                        "comment": rng.choice(OLD_COMMENTS) if rated else ""})
    c["history"] = history

    # ---- onboarding: pending (terms not accepted, no permission choices) for about half of the seeds
    if rng.random() < 0.5:
        c["settings"] = {"terms_accepted": False, "location": None, "notifications": None}
    else:
        c["settings"] = {"terms_accepted": True, "location": rng.choice(LOCATION_CHOICES),
                         "notifications": rng.choice(NOTIFY_CHOICES)}

    # ---- terms of service facts (each a seeded number; answer tasks ask for one of them)
    c["terms"] = {
        "refund_days": rng.choice([2, 3, 5, 7, 10, 14]),
        "cancel_minutes": rng.choice([2, 4, 6, 8, 12]),
        "late_minutes": rng.choice([15, 20, 25, 30, 45]),
        "late_credit": rng.choice([3, 4, 6, 8, 9]),
        "min_age": rng.choice([16, 18]),
        "retention_months": rng.choice([6, 11, 13, 24, 36]),
        "photo_hours": rng.choice([1, 24, 48, 72]),
        "version": f"{rng.randint(3, 9)}.{rng.randint(0, 9)}",
    }
    c["terms_text"] = terms_text(c["terms"])
    return c


def terms_text(t):
    """The Terms of Service shown on first run (and in Account > Terms of service): long on purpose."""
    return [
        ("1. Who we are", "Forkful connects you with independent kitchens near you and with the riders who bring your "
         "food. These terms (version " + t["version"] + ") apply every time you browse, order or pay through the app. "
         "Please read them carefully: by ticking the box at the end you agree to them."),
        ("2. Your account", f"You must be at least {t['min_age']} years old to create an account and to place orders. "
         "Keep your sign-in details private; you are responsible for orders placed from your account. One person may "
         "hold one account."),
        ("3. Prices and fees", "Menu prices are set by each kitchen and may differ from prices in the restaurant "
         "itself. A delivery fee is shown on every restaurant page before you order. Taxes are included in the prices "
         "shown. Tips are optional and are passed on to your rider in full."),
        ("4. Promo codes", "Promo codes are single-use unless the offer says otherwise, cannot be exchanged for cash "
         "and cannot be combined. Each code shows its minimum order value and the kitchens it is valid at. Expired "
         "or used codes cannot be applied again."),
        ("5. Scheduling", "Orders can be scheduled up to one day ahead in 15-minute slots. Scheduled orders are sent to "
         "the kitchen ahead of the chosen time so they arrive close to it. If a kitchen closes early, we will tell you "
         "and refund the order in full."),
        ("6. Cancelling an order", f"You can cancel free of charge within {t['cancel_minutes']} minutes of placing an "
         "order. After that the kitchen may already be cooking, and we may charge the full price of the food. "
         "Scheduled orders can be cancelled free of charge until one hour before the chosen time."),
        ("7. Late deliveries", f"If your order arrives more than {t['late_minutes']} minutes after the latest time we "
         f"estimated, we add a credit of ${t['late_credit']} to your account automatically. Credits expire after 90 "
         "days and cannot be withdrawn."),
        ("8. Refunds", f"If something is missing or wrong, request a refund in the app within {t['refund_days']} days "
         f"of delivery. We may ask for a photo of the order taken within {t['photo_hours']} hours of delivery. Refunds "
         "go back to the original payment method within 5 to 10 working days."),
        ("9. Allergies", "Kitchens list the main ingredients of every dish, but they handle common allergens and "
         "cannot guarantee that any dish is free from them. Use the special instructions box to tell the kitchen "
         "about an allergy and contact the kitchen if you are unsure."),
        ("10. Riders and safety", "Riders are independent. Please be available at the address you chose; if a rider "
         "cannot reach you for 10 minutes they may leave the order in a safe place or return it. Alcohol is only "
         "handed over after an ID check."),
        ("11. Your data", f"We keep your order history for {t['retention_months']} months and then delete or "
         "anonymise it. Location is used to show kitchens that deliver to you and to guide riders. You can change "
         "your location and notification choices at any time in Account > Privacy & permissions."),
        ("12. Reviews", "Ratings and comments you leave on delivered orders are shown to the kitchen. Do not include "
         "personal details. We may remove comments that are abusive or unrelated to the order."),
        ("13. Changes to these terms", "We may update these terms. When we do, we will show the new version in the "
         "app and ask you to accept it before your next order."),
        ("14. Contact", "Questions about these terms? Write to the Forkful help team from Account > Help. We answer "
         "within two working days."),
    ]
