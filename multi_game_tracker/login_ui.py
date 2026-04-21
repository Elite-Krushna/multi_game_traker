import tkinter as tk
from tkinter import messagebox
from auth import login, register

class LoginWindow:
    def __init__(self, root, on_success):
        self.root = root
        self.on_success = on_success

        self.root.title("Login")
        self.root.geometry("300x220")

        tk.Label(root, text="Username").pack(pady=5)
        self.username = tk.Entry(root)
        self.username.pack()

        tk.Label(root, text="Password").pack(pady=5)
        self.password = tk.Entry(root, show="*")
        self.password.pack()

        tk.Button(root, text="Login", command=self.do_login).pack(pady=5)
        tk.Button(root, text="Register", command=self.do_register).pack()

    def do_login(self):
        u = self.username.get()
        p = self.password.get()

        if login(u, p):
            messagebox.showinfo("Success", "Login successful")
            self.root.destroy()
            self.on_success(u)
        else:
            messagebox.showerror("Error", "Invalid credentials")

    def do_register(self):
        u = self.username.get()
        p = self.password.get()

        if register(u, p):
            messagebox.showinfo("Success", "User registered")
        else:
            messagebox.showerror("Error", "User already exists")