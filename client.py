import socket

serverIP=input("Enter IP address of server: ")
serverPort=int(input('Enter the port of the server: '))


menu = {
    "1": "What is the average moisture inside our kitchen fridges in the past hours, week and month?",
    "2": "What is the average water consumption per cycle across our smart dishwashers in the past hour, week and month?",
    "3": "Which house consumed more electricity in the past 24 hours, and by how much?"
}

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

try:
     if serverPort < 1 or serverPort > 65535:
          raise ValueError
     server.connect((serverIP, serverPort))
     print("Connected Server ")

     while True:
          print("\n--Menu--\n")
          print("1. "+ menu["1"])
          print("2. "+ menu["2"])
          print("3. "+ menu["3"])
          userPrompt = input("\nEnter prompt number you wish to execute (1,2,or 3): ")

          if userPrompt == "1":
               server.sendall(userPrompt.encode("utf-8"))
          elif userPrompt == "2":
               server.sendall(userPrompt.encode("utf-8"))
          elif userPrompt == "3":
               server.sendall(userPrompt.encode("utf-8")) 
          else: 
               print("Sorry, this query cannot be processed. Please try one of the supported queries. The client must also display the final result returnedby the server.")
               continue 

          header = server.recv(4)
          dataResponse = b""
          if len(header) == 4:
               size = int.from_bytes(header, "big")
               while len(dataResponse) < size:
                    chunk = server.recv(size - len(dataResponse))
                    if not chunk:
                         break
                    dataResponse += chunk
              
          if dataResponse == b"":
               print("Finished Server")
               break
          print("\n--Results--")
          print(dataResponse.decode("utf-8"))

          continueFlag = input("Place another prompt? (yes/no): ")
          if continueFlag.lower() != "yes":
               print("Session Ended")
               break
except ValueError:
     print("Invalid port number")





