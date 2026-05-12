function submitFeedback() {
    let name = document.getElementById("name").value;
    let feedback = document.getElementById("feedback").value;

    document.getElementById("output").innerHTML =
        "User: " + name + "<br>" + feedback;

    fetch("http://localhost:8080", {
        method: "POST",
        body: JSON.stringify({ name: name, feedback: feedback })
    })
    .then(response => {
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        return response.json();
    })
    .catch(error => {
        console.error('Error:', error);
    });
}
// Auto-injected by Autonova for Jest compatibility
if (typeof module !== 'undefined') { module.exports = { submitFeedback }; }