#1. Parentheses ()
#Used for function calls, function definitions, and grouping expressions.


print("Hello")
len([10, 20, 30])

def calculate_tax(amount):
    return amount * 0.18

result = (10 + 5) * 2

#2. Square brackets []
#Used for lists, accessing values, and filtering pandas DataFrames.

names = ["Ravi", "Priya", "Arun"]

print(names[0])  # Ravi

print(df["salary"])

high_earners = df[df["salary"] > 90000]

#3. Curly braces {}
#Used for dictionaries and sets, and also for f-string interpolation.

employee = {"name": "Ravi", "salary": 85000}

print(employee["name"])

unique_ids = {101, 102, 103}

print(f"Employee: {employee['name']}")