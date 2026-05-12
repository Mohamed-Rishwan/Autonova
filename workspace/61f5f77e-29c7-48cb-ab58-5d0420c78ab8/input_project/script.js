function submitFeedback() {
    try {
        let name = document.getElementById("name");
        let feedback = document.getElementById("feedback");
        let output = document.getElementById("output");

        if (name === null || feedback === null || output === null || name.value.trim() === "" || feedback.value.trim() === "") {
            throw new Error('Name, feedback, or output element is missing');
        }

        output.innerHTML =
            "User: " + name.value + "<br>" + feedback.value;

        fetch("http://localhost:8080", {
            method: "POST",
            body: JSON.stringify({ name: name.value, feedback: feedback.value })
        })
        .then(response => {
            if (!response.ok) {
                throw new Error('Server returned non-2xx status code');
            }
        })
        .catch((error) => {
            console.error('Error submitting feedback:', error);
        });
    } catch (error) {
        console.error('Error submitting feedback:', error);
    }
}
// Auto-injected by Autonova for Jest compatibility
if (typeof module !== 'undefined') { module.exports = { submitFeedback }; }