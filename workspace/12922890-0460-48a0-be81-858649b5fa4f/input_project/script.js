export function submitFeedback() {
    let name = document.getElementById("name");
    let feedback = document.getElementById("feedback");

    if (name && feedback && name.value && feedback.value) {
        document.getElementById("output").innerHTML =
            "User: " + name.value + "<br>" + feedback.value;

        fetch("http://localhost:8080", {
            method: "POST",
            body: JSON.stringify({ name: name.value, feedback: feedback.value })
        });
    }
}