import mailtrap as mt

mail = mt.Mail(
    sender=mt.Address(email="hello@ved3dcreations.com", name="Mailtrap Test"),
    to=[mt.Address(email="arjun569@gmail.com")],
    subject="You are awesome!",
    text="Congrats for sending test email with Mailtrap!",
    category="Integration Test",
)

client = mt.MailtrapClient(token="<YOUR_API_TOKEN>")
response = client.send(mail)

print(response)