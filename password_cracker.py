import random


def pass_gen(plen):
    password = ""
    charset = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890!@#$%^&*()_?><:|}]"
    for i in range(1, plen + 1):
        password = password + random.choice(charset)
        print(password)


    
plen = int(input("Enter the password length: "))
pass_gen(plen)
