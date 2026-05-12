function submitFeedback() {
    let name = document.getElementById("name").value;
    let feedback = document.getElementById("feedback").value;

    if (name && feedback) {
        fetch("http://localhost:8080", {
            method: "POST",
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ name: name, feedback: feedback })
        })
        .then(response => {
            if (response.ok) {
                document.getElementById("output").innerHTML =
                    "User: " + name + "<br>" + feedback;
                console.log('Feedback submitted successfully');
            } else {
                console.log('Error submitting feedback:', response.status);
            }
        })
        .catch(error => {
            console.log('Error submitting feedback:', error);
        });
    }
}

module.exports = { submitFeedback };