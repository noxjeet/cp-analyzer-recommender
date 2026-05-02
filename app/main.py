from requests import exceptions
from api import(
    get_user_info,
    get_user_submissions,
    get_problemset
)

def main():
    handle = input("Enter Codeforces handle: ")

    try:
        print("\nFetching user info...")
        user_info = get_user_info(handle)

        print("Name:", user_info.get("firstName", "N/A"))
        print("Rating:", user_info.get("rating", "N/A"))
        print("Max Rating:", user_info.get("maxRating", "N/A"))
        print("Rank:", user_info.get("rank", "N/A"))
    
    except Exception as e:
        if "not found" in str(e).lower():
            print("User not found. Please check the handle.")
        else:
            print(f"Something went wrong: {e}")
        return

    try:
        print("\nFetching submissions...")
        submissions = get_user_submissions(handle)
        print("Total submissions:", len(submissions))
    except Exception as e:
        if "not found" in str(e).lower():
            print("User not found. Please check the handle.")
        else:
            print(f"Something went wrong: {e}")
        return    

    try:
        print("\nFetching problemset...")
        problems = get_problemset()
        print("Total problems:", len(problems))
    except Exception as e:
        print(f"Something went wrong: {e}")
        return
    
    

if __name__ == "__main__":
    main()