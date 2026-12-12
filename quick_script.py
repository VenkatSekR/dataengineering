#!/usr/bin/env/ python3


#1.Core py Must know

print("hello world")

#variables 
name = "venky"
count = 10
price = 1.2

#str , int, float, bool

#conditions

if name == "VENKY":
    print("yey")
else: 
    print("ney")

#loops 

for i in range(count):
 print(i)

for item in ["A","B","C"]:
    print(item)

#2.Collections

#List
file = ["a.csv" , "b.csv"]

file.append("c.csv")

print(file)

#Dictionary
record = {
        "id":101,
        "name":"John"
        }

print(record["id"])

#set
ids = {1, 2, 3}

#--useful for duplicate removal

#3.Functions

def calc_tax(amount):
     return  amount * 0.18
    
tax = calc_tax(1000)

print(tax)

#4.File Handling (Very Important)

with open("sample.txt", "r") as f:
    data = f.read()

print(data)

with open("out.txt","w") as f:
    f.write("yeaaaaahhhhhhhhhh Bitch")

#5.Exception handling 

try:
    value = int("baby")
except Exception as e:
    print(e)

#6.Modules
import os 
import json
import csv
import datetime

#Most Used - os, pathlib, json, csv, datetime, logging

#7.List Comprehensions
nums = [1,2,3,4,5]

squares = [n*n for n in nums]

print(squares)
##--very Common in Transformations.

#7.PANDAS(MOST IMPORTANT LIB)

#read_csv
import pandas as pd 
df = pd.read_csv("sample.csv")
print(df)

print("========================================================================================================================================")
print("========================================================================================================================================")
print("========================================================================================================================================")

#filter
df_f = df[df["salary"] > 100000]
print(df_f)

#groupby
df_g = df.groupby("country")["city"].count()
print(df_g)

#write
df.to_csv("output_vout_index.csv", index=False)

df.to_csv("output_vin_index.csv")

#Use drop() first:

df.drop(columns=["salary", "experience"], inplace=True)
df.to_csv("output_drop_col.csv", index=False)

#Or, if you only want specific columns in the output:
df.to_csv(
    "output_specific_cols.csv",
    columns=["id", "name", "city"],
    index=False
)

#index=False → exclude the DataFrame index
#columns=[...] → choose which DataFrame columns to export
#drop(columns=[...]) → remove columns from the DataFrame itself

#9.JSON Processing
#verycommonwithAPIs
print("========================================================================================================================================")
print("========================================================================================================================================")
print("JSON=====================================================================================================================================")

import json

with open("data.json") as f:
    data = json.load(f)

for person in data:
    print(person["name"])

import psycopg2

conn = psycopg2.connect(
    host="localhost",
    database="practice_db",
    user="venky"
)

cursor = conn.cursor()

cursor.execute("SELECT * FROM employees")

rows = cursor.fetchall()

for row in rows:
    print(row)

cursor.close()
conn.close()