function submitFeedback() {
    let nameInput = document.getElementById("name");
    let feedbackInput = document.getElementById("feedback");
    let outputDiv = document.getElementById("output");

    if (nameInput && feedbackInput && outputDiv) {
        let name = nameInput.value;
        let feedback = feedbackInput.value;

        outputDiv.innerHTML = "User: " + name + "<br>" + feedback;

        if (name || feedback || (name === "" && feedback === "")) {
            fetch("http://localhost:8080", {
                method: "POST",
                body: JSON.stringify({ name: name, feedback: feedback })
            });
        }
    } else {
        if (outputDiv) {
            outputDiv.innerHTML = "";
        }
    }
}
// Auto-injected by Autonova for Jest compatibility
if (typeof module !== 'undefined') { module.exports = { submitFeedback }; }