import os
import sqlite3
import base64
import smtplib
import imaplib, email
from email.message import EmailMessage
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk, filedialog

DB_FILE = "email_system.db"

# --- DB Init ---
conn = sqlite3.connect(DB_FILE)
c = conn.cursor()
c.execute("""CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    password TEXT
)""")
c.execute("""CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient TEXT,
    sender TEXT,
    subject TEXT,
    body TEXT,
    attachment TEXT,
    timestamp TEXT,
    is_spam INTEGER
)""")
c.execute("""CREATE TABLE IF NOT EXISTS mail_accounts (
    email TEXT PRIMARY KEY,
    smtp_host TEXT,
    smtp_port INTEGER,
    imap_host TEXT,
    imap_port INTEGER,
    app_password TEXT
)""")
conn.commit()

class EmailApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gmail Tkinter Email App")
        self.current_user = None
        self.login_screen()

    # --- UI Helper ---
    def styled_button(self, parent, text, cmd):
        return tk.Button(parent, text=text, bg="#3498db", fg="white", command=cmd)

    def popup_window(self, title, fields, callback):
        win = tk.Toplevel(self.root)
        win.title(title)
        entries = {}
        for i,(lbl,opts) in enumerate(fields.items()):
            tk.Label(win,text=lbl).grid(row=i,column=0)
            ent = tk.Entry(win,show=opts.get("show",""))
            ent.grid(row=i,column=1)
            entries[lbl]=ent
        def submit():
            vals={k:e.get() for k,e in entries.items()}
            callback(vals)
            win.destroy()
        tk.Button(win,text="OK",command=submit).grid(row=len(fields),column=0,columnspan=2)

    # --- Auth ---
    def login_screen(self):
        for w in self.root.winfo_children(): w.destroy()
        tk.Label(self.root,text="Login").pack()
        self.u=tk.Entry(self.root); self.u.pack()
        self.p=tk.Entry(self.root,show="*"); self.p.pack()
        self.styled_button(self.root,"Login",self.handle_login).pack()
        self.styled_button(self.root,"Register",self.handle_register).pack()

    def handle_login(self):
        u,p=self.u.get(),self.p.get()
        c.execute("SELECT * FROM users WHERE username=? AND password=?",(u,p))
        if c.fetchone():
            self.current_user=u; self.main_menu()
        else: messagebox.showerror("Err","Bad login")

    def handle_register(self):
        u,p=self.u.get(),self.p.get()
        try:
            c.execute("INSERT INTO users VALUES(?,?)",(u,p)); conn.commit(); messagebox.showinfo("OK","Registered")
        except: messagebox.showerror("Err","Exists")

    # --- Menu ---
    def main_menu(self):
        for w in self.root.winfo_children(): w.destroy()
        tk.Label(self.root,text=f"Welcome {self.current_user}").pack()
        self.styled_button(self.root,"Compose",self.compose_window).pack()
        self.styled_button(self.root,"Inbox",lambda:self.view_mailbox("inbox")).pack()
        self.styled_button(self.root,"Sent",lambda:self.view_mailbox("sent")).pack()
        self.styled_button(self.root,"Configure Gmail",self.configure_mail_account).pack()
        self.styled_button(self.root,"Sync Gmail",self.sync_gmail).pack()
        self.styled_button(self.root,"Logout",self.login_screen).pack()

    # --- Compose ---
    def compose_window(self):
        win=tk.Toplevel(self.root)
        win.title("Compose")
        to=tk.Entry(win);sub=tk.Entry(win);body=tk.Text(win,width=40,height=10)
        to.grid(row=0,column=1); sub.grid(row=1,column=1); body.grid(row=2,column=1)
        tk.Label(win,text="To").grid(row=0,column=0)
        tk.Label(win,text="Subject").grid(row=1,column=0)
        tk.Label(win,text="Body").grid(row=2,column=0)
        attach_var={"data":None,"name":None}
        def attach():
            fn=filedialog.askopenfilename();
            if fn:
                with open(fn,"rb") as f: attach_var["data"]=base64.b64encode(f.read()).decode(); attach_var["name"]=os.path.basename(fn)
        tk.Button(win,text="Attach",command=attach).grid(row=3,column=0)
        def send():
            c.execute("SELECT email,app_password FROM mail_accounts LIMIT 1"); row=c.fetchone()
            if not row: messagebox.showerror("Err","No Gmail configured"); return
            from_email,app_pwd=row
            ok,msg=self.send_via_gmail_app_password(from_email,app_pwd,to.get(),sub.get(),body.get("1.0",tk.END),attach_var["data"],attach_var["name"])
            if ok: messagebox.showinfo("OK","Sent"); win.destroy()
            else: messagebox.showerror("Err",msg)
        tk.Button(win,text="Send",command=send).grid(row=3,column=1)

    # --- View mailbox ---
    def view_mailbox(self,box):
        win=tk.Toplevel(self.root)
        win.title(box)
        tree=ttk.Treeview(win,columns=("id","from","to","sub","time"),show="headings")
        for h in ("id","from","to","sub","time"): tree.heading(h,text=h)
        tree.pack(fill="both",expand=True)
        if box=="inbox":
            c.execute("SELECT id,sender,recipient,subject,timestamp FROM emails WHERE recipient=?",(self.current_user,))
        else:
            c.execute("SELECT id,sender,recipient,subject,timestamp FROM emails WHERE sender=?",(self.current_user,))
        for r in c.fetchall(): tree.insert("",tk.END,values=r)

    # --- Gmail Config ---
    def configure_mail_account(self):
        def on_save(vals):
            email_addr=vals["Email"]; app_pwd=vals["App Password"]
            if not email_addr or not app_pwd: return
            c.execute("REPLACE INTO mail_accounts VALUES(?,?,?,?,?,?)",(email_addr,"smtp.gmail.com",465,"imap.gmail.com",993,app_pwd))
            conn.commit(); messagebox.showinfo("OK","Saved")
        self.popup_window("Configure Gmail",{"Email":{},"App Password":{"show":"*"}},on_save)

    # --- Gmail Send ---
    def send_via_gmail_app_password(self,from_email,app_password,to_email,subject,body,attachment_b64=None,attachment_name=None):
        try:
            msg=EmailMessage()
            msg["From"]=from_email; msg["To"]=to_email; msg["Subject"]=subject
            msg.set_content(body)
            if attachment_b64 and attachment_name:
                data=base64.b64decode(attachment_b64)
                msg.add_attachment(data,maintype="application",subtype="octet-stream",filename=attachment_name)
            with smtplib.SMTP_SSL("smtp.gmail.com",465) as server:
                server.login(from_email,app_password)
                server.send_message(msg)
            ts=datetime.now().isoformat()
            c.execute("INSERT INTO emails(recipient,sender,subject,body,attachment,timestamp,is_spam) VALUES(?,?,?,?,?,?,0)",(to_email,from_email,subject,body,attachment_b64,ts))
            conn.commit()
            return True,"OK"
        except Exception as e:
            return False,str(e)

    # --- Gmail Fetch ---
    def fetch_gmail_inbox_app_password(self,email_account,app_password):
        try:
            M=imaplib.IMAP4_SSL("imap.gmail.com",993)
            M.login(email_account,app_password)
            M.select("INBOX")
            typ,data=M.search(None,'UNSEEN')
            ids=data[0].split()
            count=0
            for num in ids[-20:]:
                typ,msg_data=M.fetch(num,'(RFC822)')
                raw=msg_data[0][1]; msg=email.message_from_bytes(raw)
                subject=str(email.header.make_header(email.header.decode_header(msg.get("Subject") or "")))
                sender=email.utils.parseaddr(msg.get("From"))[1]
                recipient=email.utils.parseaddr(msg.get("To"))[1] or email_account
                body=""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type()=="text/plain" and part.get_content_disposition()!="attachment":
                            body=part.get_payload(decode=True).decode(errors="replace")
                            break
                else:
                    body=msg.get_payload(decode=True).decode(errors="replace")
                ts=datetime.now().isoformat()
                c.execute("INSERT INTO emails(recipient,sender,subject,body,attachment,timestamp,is_spam) VALUES(?,?,?,?,?,?,0)",(recipient,sender,subject,body,None,ts))
                conn.commit(); count+=1
                M.store(num,'+FLAGS','\\Seen')
            M.logout(); return count
        except Exception as e: return 0

    def sync_gmail(self):
        c.execute("SELECT email,app_password FROM mail_accounts LIMIT 1"); row=c.fetchone()
        if not row: messagebox.showerror("Err","No Gmail configured"); return
        email_addr,app_pwd=row
        n=self.fetch_gmail_inbox_app_password(email_addr,app_pwd)
        messagebox.showinfo("OK",f"Fetched {n} mails")

# --- Run ---
root=tk.Tk()
app=EmailApp(root)
root.mainloop()