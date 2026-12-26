import matplotlib.pyplot as plt
import sys
import numpy as np
import hashlib
import sqlite3
import os
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject, Slot, QUrl
from datetime import date
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from calendar import monthrange
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Backend(QObject):

    def __init__(self,window):
        super().__init__()
        self.okno = window
        self.key = ""
        self.edit_id = None
        self.edit_typ = None
        self.user = None
        self.conn = sqlite3.connect("wydatki.db")
        self.cursor = self.conn.cursor()
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE,
        password TEXT NOT NULL,
        salt TEXT NOT NULL
        )""")
        self.conn.commit()
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS wydatki (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        kwota TEXT NOT NULL,
        data DATE NOT NULL,
        owner TEXT NOT NULL,
        kategoria TEXT NOT NULL)""")
        self.conn.commit()

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS przychody(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        kwota DOUBLE NOT NULL,
        podatek DECIMAL ,
        data DATE NOT NULL,
        owner TEXT NOT NULL,
        kategoria TEXT NOT NULL)""")
        self.conn.commit()

        self.folder_path = Path("wykresy")
        self.folder_path.mkdir(parents=True, exist_ok=True)


    @Slot(str,str,result=bool)
    def register_user(self, email, password):
        try:
            self.cursor.execute("""
            INSERT INTO users (email, password,salt) VALUES (?, ?,?)""",
                            (email, hashlib.sha256(password.encode("utf-8")).hexdigest(),os.urandom(16)))
            self.conn.commit()
            self.cursor.execute("SELECT * FROM users WHERE email = ?",(email,))
            data = self.cursor.fetchone()
            print(data)
            return True
        except Exception as e :
            print(e)
            return False


    @Slot(str, str, result=bool)
    def parse_password(self, login, password):
        try:
            self.cursor.execute("""
                SELECT * FROM users WHERE email = ?""", (login,))
            user = self.cursor.fetchone()
            self.user = user[1]
            if user[2] == hashlib.sha256(password.encode()).hexdigest():
                print(True)
                salt = user[3]
                self.key = self.generuj_klucz(password,salt)
                return True
            else:
                print(False)
                return False
        except Exception as e:
            print(e)
            return False

    @Slot(str, float, float, str, result=bool)
    def dodaj_przychod(self, name, kwota, podatek, kategoria):
        print(name, kwota, podatek, kategoria)
        try:
            self.cursor.execute("""
                INSERT INTO przychody (name,kwota,podatek,data,owner,kategoria)
                VALUES (?,?,?,?,?,?)""", (self.szyfruj(name, self.key), self.szyfruj(str(kwota), self.key), podatek,
                                          date.today().isoformat(), self.user, self.szyfruj(kategoria, self.key)))
            self.conn.commit()
            self.cursor.execute("SELECT * FROM przychody ")
            data = self.cursor.fetchall()
            print(data)
            return True
        except Exception as e:
            print(e)
            return False

    @Slot(str, float, str, result=bool)
    def dodaj_wydatek(self, name, kwota, kategoria):
        print(name, kwota, kategoria)
        teraz = date.today()
        self.cursor.execute("""
                INSERT INTO wydatki (name, kwota, data,owner,kategoria)
                VALUES (?, ?, ?,?,?)
            """, (self.szyfruj(name, self.key), self.szyfruj(str(kwota), self.key), teraz.isoformat(), self.user,
                  self.szyfruj(kategoria, self.key)))
        self.conn.commit()
        self.cursor.execute("SELECT * FROM wydatki ")
        data = self.cursor.fetchall()
        print(data)
        return True

    @Slot(str,int,result=bool)
    def del_data(self,tabela, data_id):
        print(tabela, data_id)
        dozwolone_tabele = ["wydatki","przychody"]

        if tabela  in dozwolone_tabele:
            self.cursor.execute(f"DELETE FROM {tabela} WHERE id={data_id}")
            self.conn.commit()
            return True
        else:
            return False


    @Slot(int,str)
    def edit_wydatki(self,data_id,typ):
        print("Editing wydatki")
        print(data_id,typ)
        page = Path(__file__).parent / "edit.html"
        self.edit_id = data_id
        self.edit_typ = typ
        print("self.edit_typ",self.edit_typ)
        self.okno.load(QUrl.fromLocalFile(page.resolve()))


    @Slot(result="QVariantList")
    def get_edit_id_and_typ(self):
        print("Getting edit id")

        if self.edit_id:
            print()
            return [self.edit_id, str(self.edit_typ)]
        else:
            return [-1]


    @Slot(result="QVariantList")
    def edit_info(self):
        print("Editing info")
        try:
            if self.edit_typ == "wydatki":
                self.cursor.execute("SELECT * FROM wydatki WHERE id = ? ",(self.edit_id,))
                data = self.cursor.fetchone()
                data = list(data)
                print(data)
                data[1] = self.deszyfruj(data[1],self.key)
                data[2] = self.deszyfruj(data[2],self.key)
                data[5] = self.deszyfruj(data[5],self.key)
                print(data)
                return [self.edit_typ] + data
            elif self.edit_typ == "przychody":
                self.cursor.execute("SELECT * FROM przychody WHERE id = ? ",(self.edit_id,))
                data = self.cursor.fetchone()
                data = list(data)
                data[1] = self.deszyfruj(data[1], self.key)
                data[2] = self.deszyfruj(data[2], self.key)
                data[6] = self.deszyfruj(data[6], self.key)

                return [self.edit_typ] + data
            return []
        except Exception as e:
            print(e)
            return []


    @Slot(str,result="QVariantList")
    def return_data(self,typ = "all"):
        print("Returning data")
        dozwolone_tabele = ["wydatki","przychody"]

        #if tabela not in dozwolone_tabele:
        #    return []

        if typ == dozwolone_tabele[0]:
            self.cursor.execute(f"SELECT * FROM {dozwolone_tabele[0]} WHERE owner=?  ORDER BY data DESC, id DESC",(self.user,))
            wyniki = self.cursor.fetchall()
            wyniki = [list(row) for row in wyniki]
            for row in wyniki:
                row[1] = self.deszyfruj(row[1], self.key)
                row[2] = self.deszyfruj(row[2], self.key)
                row[5] = self.deszyfruj(row[5], self.key)
            return wyniki
        elif typ == dozwolone_tabele[1]:
            self.cursor.execute(f"SELECT * FROM {dozwolone_tabele[1]} WHERE owner=?  ORDER BY data DESC, id DESC  " ,
                                (self.user,))
            wyniki_2 = self.cursor.fetchall()
            wyniki_2 = [list(row) for row in wyniki_2]
            for row in wyniki_2:
                row[1] = self.deszyfruj(row[1], self.key)
                row[2] = self.deszyfruj(row[2], self.key)
                row[6] = self.deszyfruj(row[6], self.key)

            return wyniki_2


        self.cursor.execute(f"SELECT * FROM {dozwolone_tabele[0]} WHERE owner=?  ORDER BY data DESC, id DESC LIMIT 10 ", (self.user,))


        wyniki = self.cursor.fetchall()
        self.cursor.execute(f"SELECT * FROM {dozwolone_tabele[1]} WHERE owner=?  ORDER BY data DESC, id DESC LIMIT 10 ",
                            (self.user,))
        print(wyniki)
        wyniki_2 = self.cursor.fetchall()
        wyniki_2 = [list(row) for row in wyniki_2]
        wyniki = [list(row) for row  in wyniki]
        for row in wyniki:
            row[1] = self.deszyfruj(row[1],self.key)
            row[2] = self.deszyfruj(row[2],self.key)
            row[5] = self.deszyfruj(row[5],self.key)
            row.append("")
            row.append("wydatki")


        for row in wyniki_2:
            row[1] = self.deszyfruj(row[1],self.key)
            row[2] = self.deszyfruj(row[2],self.key)
            row[6] = self.deszyfruj(row[6],self.key)
            row.append("przychody")


        print(wyniki)
        print(wyniki_2)
        return wyniki + wyniki_2


    @Slot(str, float,str, float, result=bool)
    def update_wydatki(self,name,kwota,kategoria,podatek=None):
        print("Updating wydatki")
        print(name,kwota,podatek)
        dane = {
            "name":name if name else None,
            "kwota":kwota if kwota else None ,
            "podatek":podatek if podatek else None,
            "kategoria":kategoria if kategoria else None
        }
        zmiany = {k: v for k,v in dane.items() if v is not None}

        if zmiany:
            try:
                kolumny = ", ".join(f"{k} = ?" for k in zmiany)
                query = f"UPDATE {self.edit_typ} SET {kolumny} WHERE id = ?"
                self.cursor.execute(query,(*zmiany.values(),self.edit_id))
                self.conn.commit()
                self.edit_id = None
                self.edit_typ = None
                print("true")
                return True
            except Exception as e:
                print(e)
                return False
        else:
            return False


    @Slot(str, str, str,str, result="QVariantList")
    def filtruj(self, data_od, data_do, typ,kategoria=""):
        print(kategoria)

        if typ not in ["wydatki", "przychody"]:
            return []

        self.cursor.execute(
            f"""
            SELECT * FROM {typ}
            WHERE data >= ? AND data <= ? {f"AND kategoria = ?" if kategoria else ''}
            ORDER BY data DESC 
            """,
            (data_od, data_do,kategoria)
        )

        return [list(x) for x in self.cursor.fetchall()]


    @Slot()
    def load_login_page(self):
        print("Loading login page")
        login_page = Path(__file__).parent / "logowanie.html"
        self.okno.load(QUrl.fromLocalFile(login_page.resolve()))


    @Slot()
    def load_index_page(self):
        print("Loading index page")
        index_page = Path(__file__).parent / "index.html"
        self.okno.load(QUrl.fromLocalFile(index_page.resolve()))


    @Slot()
    def load_wykresy_page(self):
        print("Loading index page")
        index_page = Path(__file__).parent / "wykresy.html"
        self.okno.load(QUrl.fromLocalFile(index_page.resolve()))


    @Slot()
    def load_dane_page(self):
        print("Loading index page")
        index_page = Path(__file__).parent / "dane.html"
        self.okno.load(QUrl.fromLocalFile(index_page.resolve()))


    @Slot()
    def load_register_page(self):
        print("Loading register page")
        register_page = Path(__file__).parent / "register.html"
        self.okno.load(QUrl.fromLocalFile(register_page.resolve()))


    @Slot()
    def load_dodaj_page(self):
        print("Loading doda page")
        dodaj_page = Path(__file__).parent / "dodaj.html"
        self.okno.load(QUrl.fromLocalFile(dodaj_page.resolve()))


    def generuj_klucz(self,haslo, salt):
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=1_200_000
        )

        return kdf.derive(haslo.encode("utf-8"))


    def szyfruj(self,dane, klucz):


        nonce = os.urandom(12)

        aes = AESGCM(klucz)

        zaszyfrowane = aes.encrypt(
            nonce,
            dane.encode("utf-8"),
            None
        )

        return nonce + zaszyfrowane


    def deszyfruj(self,dane, klucz):

        nonce = dane[:12]

        zaszyfrowane = dane[12:]


        aes = AESGCM(klucz)

        odszyfrowane = aes.decrypt(
            nonce,
            zaszyfrowane,
            None
        )

        return odszyfrowane.decode("utf-8")


    def oblicz(self, rok, tabela,miesiac=None):
        buffer = []

        if tabela not in ["wydatki", "przychody"]:
            return []
        if miesiac is None:

            for i in range(1, 13):
                self.cursor.execute(f"""
                    SELECT * FROM {tabela}
                    WHERE strftime('%Y', data) = ?
                    AND strftime('%m', data) = ?
                    ORDER BY data DESC
                """, (str(rok), str(i).zfill(2)))

                buffer.append(sum(x[2] for x in self.cursor.fetchall()))

            return buffer
        else:
            self.cursor.execute(f"""
                                SELECT * FROM {tabela}
                                WHERE strftime('%Y', data) = ?
                                AND strftime('%m', data) = ?
                                ORDER BY data DESC
                            """, (str(rok), str(miesiac).zfill(2)))

            return [sum(x[2] for x in self.cursor.fetchall())][0]

    def oblicz_kolowy(self,typ):
        data = {
            "Niesklasyfikowane": 0,
        }
        if typ == "wydatki":
            self.cursor.execute(f"SELECT * FROM wydatki WHERE owner=? ", (self.user,))
            wydatki = self.cursor.fetchall()

            for i in wydatki:
                kategoria = i[5]
                if kategoria not in data and kategoria != "":
                    data[f"{kategoria}"] = 1
                else:
                    data[f"{kategoria}" if kategoria else "Niesklasyfikowane"] += 1
        elif typ == "przychody":

            self.cursor.execute(f"SELECT * FROM przychody WHERE owner=? ", (self.user,))
            przychody = self.cursor.fetchall()


            for i in przychody :
                kategoria = i[6]
                if kategoria not in data and kategoria != "":
                    data[f"{kategoria}"] = 1
                else:
                    data[f"{kategoria}" if kategoria else "Niesklasyfikowane"] += 1

        print(data)
        return data

    @Slot(str)
    def generuj_wykres_kolowy_kategorie(self,typ):
        data = self.oblicz_kolowy(typ)

        labels = list(data.keys())
        values = list(data.values())

        plt.figure(figsize=(8, 8))

        plt.pie(
            values,
            labels=labels,
            autopct="%1.1f%%",
            startangle=90
        )

        plt.title("Wydatki według kategorii")
        plt.axis("equal")
        plt.show()


    @Slot(int,result=bool)
    def generuj_wykres_slupkowy_rok(self,rok):
        print(rok)
        miesiace_d = {1:"Styczeń",2:"Luty",3:"Marzeć",4:"Kwiecień",5:"Maj",6:"Czerwiec",7:"Lipiec",8:"Sierpień",9:"Wrzesień",10:"Październik",11:"Listopad",12:"Grudzień"}
        miesiace = list(miesiace_d.values())
        wydatki = self.oblicz(rok,'wydatki')
        przychody = self.oblicz(rok,'przychody')
        x = np.arange(len(miesiace))
        szerokosc = 0.35

        plt.figure(figsize=(10, 5))

        slupki =plt.bar(x - szerokosc / 2, wydatki, szerokosc, label="Wydatki")
        slupki1 =plt.bar(x + szerokosc / 2, przychody, szerokosc, label="Przychody")

        plt.bar_label(slupki, fmt="%.0f zł", padding=3)
        plt.bar_label(slupki1, fmt="%.0f zł", padding=3)

        plt.xticks(x, miesiace)
        plt.ylabel("Kwota (zł)")
        plt.title("Porównanie przychodów i wydatków")
        plt.legend()

        plt.tight_layout()
        plt.savefig("./wykresy/wykres_rok.png", dpi=150, bbox_inches="tight")
        plt.close()

        return True

    def oblicz_dziennie(self, rok, tabela, miesiac):

        if tabela not in ["wydatki", "przychody"]:
            return []

        liczba_dni = monthrange(rok, miesiac)[1]

        # Domyślnie każdy dzień ma wartość 0
        wyniki = [0.0] * liczba_dni

        self.cursor.execute(f"""
            SELECT
                CAST(strftime('%d', data) AS INTEGER),
                SUM(kwota)
            FROM {tabela}
            WHERE strftime('%Y', data) = ?
            AND strftime('%m', data) = ?
            GROUP BY strftime('%d', data)
        """, (str(rok), str(miesiac).zfill(2)))

        for dzien, suma in self.cursor.fetchall():
            wyniki[dzien - 1] = suma

        return wyniki


    @Slot(int, int, result=bool)
    def generuj_wykres_slupkowy_miesiac(self, rok, miesiac):
        try:
            miesiace_d = {
                1: "Styczeń", 2: "Luty", 3: "Marzec",
                4: "Kwiecień", 5: "Maj", 6: "Czerwiec",
                7: "Lipiec", 8: "Sierpień", 9: "Wrzesień",
                10: "Październik", 11: "Listopad", 12: "Grudzień"
            }

            if miesiac not in miesiace_d:
                return False

            # Liczba dni w wybranym miesiącu
            liczba_dni = monthrange(rok, miesiac)[1]



            # Oś X
            x = np.arange(1, liczba_dni + 1)



            fig, ax = plt.subplots(figsize=(13, 6))

            # Słupki wydatków i przychodów


            ax.set_xticks(x)
            ax.set_xticklabels(x)

            ax.set_xlabel("Dzień miesiąca")
            ax.set_ylabel("Kwota (zł)")

            ax.set_title(
                f"Przychody i wydatki – {miesiace_d[miesiac]} {rok}"
            )

            ax.legend()
            ax.grid(axis="y", alpha=0.3)
            ax.set_axisbelow(True)

            plt.tight_layout()

            # Utworzenie folderu, jeżeli nie istnieje
            Path("./wykresy").mkdir(parents=True, exist_ok=True)

            plt.savefig("./wykresy/wykres.png", dpi=150)
            plt.close(fig)

            return True

        except Exception as e:
            print("Błąd generowania wykresu:", e)
            plt.close("all")
            return False


#ustawienia okna
app = QApplication(sys.argv)
okno = QWebEngineView()
backend = Backend(okno)
channel = QWebChannel()
channel.registerObject("backend",backend)
okno.page().setWebChannel(channel)
okno.setWindowTitle("Aplikacja do wydatków")
okno.resize(1000, 700)
sciezka = Path(__file__).parent / "index.html"
logowanie = Path(__file__).parent / "logowanie.html"
okno.load(QUrl.fromLocalFile(logowanie.resolve()))
okno.show()
sys.exit(app.exec())
