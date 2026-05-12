function submitFeedback() {
    let nameElement = document.getElementById("name");
    let feedbackElement = document.getElementById("feedback");
    let outputElement = document.getElementById("output");

    if (!nameElement) {
        throw new Error('Element with ID "name" not found');
    }

    if (!feedbackElement) {
        throw new Error('Element with ID "feedback" not found');
    }

    if (!outputElement) {
        throw new Error('Element with ID "output" not found');
    }

    let name = nameElement.value;
    let feedback = feedbackElement.value;

    outputElement.innerHTML = "User: " + name + "<br>" + feedback;

    try {
        fetch("http://localhost:8080", {
            method: "POST",
            body: JSON.stringify({ name: name, feedback: feedback })
        })
        .then(response => {
            if (!response.ok) {
                return response.json().then(data => {
                    throw new Error(`Fetch request failed with status ${response.status}: ${JSON.stringify(data)}`);
                });
            }
            return response.json();
        })
        .catch(error => {
            if (error instanceof TypeError && error.message.includes('Converting circular structure to JSON')) {
                throw new Error('JSON.stringify throws exception');
            } else {
                throw new Error(`Fetch request failed: ${error.message}`);
            }
        });
    } catch (error) {
        if (error instanceof TypeError && error.message.includes('Converting circular structure to JSON')) {
            throw new Error('JSON.stringify throws exception');
        } else {
            throw error;
        }
    }
}

export { submitFeedback };