from flask import Flask, render_template, request, redirect, url_for, flash, session
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import requests

# MySQL connector
import mysql.connector
from mysql.connector import Error

# NOTE: passwords are stored in plain text (insecure!).
# In production you should ALWAYS hash passwords.

app = Flask(__name__)
app.secret_key = "change_this_to_a_random_secret_in_prod"

# Load dataset
df = pd.read_csv("movie_dataset.csv")
movies = df[["title", "overview", "genres", "keywords"]].fillna("")

# Weighted combination (genres & keywords stronger)
movies["combined"] = (
    movies["overview"] + " " +
    movies["genres"] * 2 + " " +
    movies["keywords"] * 3
)

# TF-IDF + Cosine Similarity
tfidf = TfidfVectorizer(stop_words="english")
tfidf_matrix = tfidf.fit_transform(movies["combined"])
cosine_sim = cosine_similarity(tfidf_matrix)

# TMDb API
TMDB_API_KEY = "c377bb009aa05e7f3a992388293d3339"
TMDB_SEARCH_URL = "https://api.themoviedb.org/3/search/movie"
TMDB_MOVIE_URL = "https://api.themoviedb.org/3/movie/{}"
TMDB_IMG_BASE = "https://image.tmdb.org/t/p/w500"


def fetch_movie_data(title):
    params = {"api_key": TMDB_API_KEY, "query": title}
    res = requests.get(TMDB_SEARCH_URL, params=params).json()

    if not res.get("results"):
        return None

    movie = res["results"][0]
    movie_id = movie["id"]

    # Fetch additional details
    details = requests.get(TMDB_MOVIE_URL.format(movie_id), params={"api_key": TMDB_API_KEY}).json()
    videos = requests.get(TMDB_MOVIE_URL.format(movie_id) + "/videos", params={"api_key": TMDB_API_KEY}).json()


    trailer = None
    if videos.get("results"):
        for v in videos["results"]:
            if v["site"] == "YouTube" and v["type"] == "Trailer":
                trailer = f"https://www.youtube.com/embed/{v['key']}"
                break

    return {
        "poster": TMDB_IMG_BASE + movie["poster_path"] if movie.get("poster_path") else "https://via.placeholder.com/300x450?text=No+Image",
        "rating": details.get("vote_average", "N/A"),
        "release": details.get("release_date", "N/A")[:4] if details.get("release_date") else "N/A",
        "trailer": trailer,
    }

def recommend_movie(title, num=5):
    if title.lower() not in movies["title"].str.lower().values:
        return []

    idx = movies[movies["title"].str.lower() == title.lower()].index[0]
    sim_scores = cosine_sim[idx]
    similar_idx = sim_scores.argsort()[-num - 1: -1][::-1]

    recs = []
    for i in similar_idx:
        movie_title = movies.iloc[i]["title"]
        meta = fetch_movie_data(movie_title) or {}
        recs.append({
            "title": movie_title,
            "overview": movies.iloc[i]["overview"] or "No overview available.",
            "genre": movies.iloc[i]["genres"],
            "poster": meta.get("poster"),
            "rating": meta.get("rating"),
            "release": meta.get("release"),
            "trailer": meta.get("trailer")
        })
    return recs


@app.route("/search", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        user_movie = request.form.get("movie")
        recs = recommend_movie(user_movie, 6)
        return render_template("result.html", title=user_movie, recs=recs)

    # Only send movie titles for fast load
    movie_titles = movies["title"].tolist()
    return render_template("index.html", movies=movie_titles)
@app.route("/", methods=["GET", "POST"])
def login():
    # Render login page (GET) or process login (POST)
    if request.method == "POST":
        username_or_email = request.form.get("username_or_email", "").strip()
        password = request.form.get("password", "")

        if not username_or_email or not password:
            flash("Please provide both username/email and password", "danger")
            return render_template("login.html")

        try:
            conn = mysql.connector.connect(
                host="localhost",
                user="piyush",
                password="piyush17",
                database="movieproject",
            )
            cursor = conn.cursor(dictionary=True)
         
            cursor.execute(
                "SELECT * FROM user WHERE username = %s OR email = %s LIMIT 1",
                (username_or_email, username_or_email),
            )
            user = cursor.fetchone()
        except Error as e:
            flash("Database connection error: %s" % e, "danger")
            user = None
        finally:
            try:
                cursor.close()
                conn.close()
            except Exception:
                pass

        if not user:
            flash("User not found", "danger")
            return render_template("login.html")

     
        stored_pw = user.get("password")
        if stored_pw and stored_pw == password:
       
            session["user_id"] = user.get("username")
            session["email"] = user.get("email")
            flash("Logged in successfully", "success")
            return redirect(url_for("index"))
        else:
            flash("Invalid credentials", "danger")
            return render_template("login.html")

    # GET
    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("Please fill all fields", "danger")
            return render_template("signup.html")

 
        hashed = password

        try:
            conn = mysql.connector.connect(
                host="localhost",
                user="piyush",
                password="piyush17",
                database="movieproject",
            )
            cursor = conn.cursor()
            # Ensure unique username/email - simple check
            cursor.execute("SELECT COUNT(*) FROM user WHERE username = %s OR email = %s", (username, email))
            (count,) = cursor.fetchone()
            if count > 0:
                flash("Username or email already exists", "danger")
                cursor.close()
                conn.close()
                return render_template("signup.html")

            cursor.execute("INSERT INTO user (username, password, email) VALUES (%s, %s, %s)", (username, hashed, email))
            conn.commit()
            cursor.close()
            conn.close()
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
        except Error as e:
            flash("Database error: %s" % e, "danger")
            return render_template("signup.html")

    return render_template("signup.html")

if __name__ == "__main__":
    app.run(debug=True)
