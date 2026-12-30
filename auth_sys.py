print("====LOGIN====")


while True:
    user = input("Enter User: ")
    passwrd = input("Enter Password: ")

    if user == "admin" and passwrd == "root":
      print("Logged in Sucessfully!!")
      break
    
    else:
        print("Wrong password Please try again!")

