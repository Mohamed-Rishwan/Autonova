function submitFeedback() {
    let name = document.getElementById("name").value;
    let feedback = document.getElementById("feedback").value;

    document.getElementById("output").innerHTML =
        "User: " + name + "<br>" + feedback;

    fetch("http://localhost:8080", {
        method: "POST",
        body: JSON.stringify({ name: name, feedback: feedback })
    });
}