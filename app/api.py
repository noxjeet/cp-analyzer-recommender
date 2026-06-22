import requests

BASE_URL = "https://codeforces.com/api"

# this API call is to get user info
def get_user_info(handle):
    url = f"{BASE_URL}/user.info?handles={handle}"
    response = requests.get(url)
    data = response.json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user info"))
    return data["result"][0]

def get_user_submissions(handle):
    url = f"{BASE_URL}/user.status?handle={handle}"
    response = requests.get(url)
    data = response.json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user submissions"))
    return data["result"][:5000]

def get_problemset():
    url = f"{BASE_URL}/problemset.problems"
    response = requests.get(url)
    data = response.json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching problemset"))
    return data["result"]["problems"]

def get_user_rating_history(handle):
    url = f"{BASE_URL}/user.rating?handle={handle}"
    response = requests.get(url)
    data = response.json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user rating history"))
    return data["result"]