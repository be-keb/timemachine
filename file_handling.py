'''
open("file path", "what to do with fie e.g r for read w for write etc.")
file.read reads the file and stores content in the content variable
using with is more preferable
'''
file = open("nigga.txt", "w")
content = "NIGGAA"
print(file.write(content))
file.close()

with open("nigga.txt", "r") as file:
    print(file.read())