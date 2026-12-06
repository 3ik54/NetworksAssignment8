##Assignment 8
Kimberly Martinez and Eloisa Vera-Martinez

#Questions
1. Explain how the system connects to and retrieves data from the relevant sources
    The client connects to the server over the TCP on port 1028 and sends the number of the selected questions(1,2,or 3).
    The server connects to 2 databases: local database(House A) and remote database (House B). 
    In DataNiz stores information such as topic, boared name, timestamp, and sensor values.
    For each question the server will have an SQL query that grabs rows matching topic, board, requested time window and relevant sensors. Doing some calculations along the way such as totals and unit type conversions.

2. How distributed query processing was implemented
    The server checkers whether the local database covers the whole time window. If the window starts after sharing began it will just use only local data. Otherwise, it will grab missing earlier data from the House B's database and combine it with local. 

3. How query completeness was determined
    A result is only complete when it includes all readings in the time window. Before and after sharing.

4. How DataNiz metadata and data sharing were used
    The topic identifies the house, the board name identifies the device, and the sensor name identifies the measurement. After both Houses generate local data, device sharing turned on in DataNiz and sharing records begin.

#Instructions:
1. Create an .env file which should be in the same folder of the server_v3.py file
How it should look is like:
DATABASE_URL="URLofHouseATeammate"
REMOTE_DATABASE_URL="URLofHouseBTeammate"
PORT=1028
REMOTE_VIRTUAL_TABLE=public."TEAMMATE_B_TABLE_NAME"
SHARING_START="2027-01-01 00:00:00"
MAINS_VOLTAGE=120
MAX_DT_SECONDS=300

2. Update the variables/keywords in server.py that are specific to your own DataNiz set up. 
ex. Topics, Board Keywords, Sensor Names, Table Names

3. Execute the server_v3.py file

4. Promptly execute the client.py file. Failure to do so comes at a risk of timeing out of connecting to server window.

5. On cleint, enter the server's external IP address and port 1028

6. Choose 1,2,or 3 from the menu.
